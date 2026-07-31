"""Disparador de e-mails em massa: monta mensagens MIME e envia via SMTP."""

import logging
import mimetypes
import smtplib
import time
from dataclasses import dataclass
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

from .template import personalizar

logger = logging.getLogger("automacao_email")


class ErroDeAnexo(Exception):
    """Lançada quando um anexo configurado para a campanha não existe."""


@dataclass
class ResultadoEnvio:
    """Resultado do envio para um único contato (linha do relatório final)."""

    email: str
    nome: str
    status: str  # "enviado", "simulado" ou "falha"
    detalhe: str = ""
    anexos: str = ""


def carregar_anexos(caminhos: list[str]) -> list[tuple[str, bytes, str, str]]:
    """
    Lê os anexos do disco UMA única vez, para reuso em toda a campanha.

    Ler o arquivo a cada contato desperdiçaria I/O: numa campanha de 500
    envios, o mesmo PDF seria lido 500 vezes. Aqui ele é lido uma vez e
    mantido em memória.

    Args:
        caminhos: Caminhos dos arquivos a anexar.

    Returns:
        Lista de tuplas (nome_arquivo, conteudo, tipo, subtipo).

    Raises:
        ErroDeAnexo: Se algum arquivo não existir ou for um diretório.
    """
    anexos = []
    for caminho in caminhos:
        arquivo = Path(caminho)
        if not arquivo.is_file():
            raise ErroDeAnexo(f"Anexo não encontrado: '{caminho}'.")

        tipo_mime, _ = mimetypes.guess_type(arquivo.name)
        tipo, _, subtipo = (tipo_mime or "application/octet-stream").partition("/")

        conteudo = arquivo.read_bytes()
        anexos.append((arquivo.name, conteudo, tipo, subtipo))
        logger.info("Anexo carregado: %s (%.1f KB)", arquivo.name, len(conteudo) / 1024)

    return anexos


def montar_mensagem(
    remetente: str,
    nome_remetente: str,
    destinatario: str,
    assunto: str,
    corpo: str,
    anexos: list[tuple[str, bytes, str, str]] | None = None,
    corpo_html: str | None = None,
) -> MIMEMultipart:
    """
    Monta a mensagem MIME personalizada de um contato.

    Estrutura gerada (multipart/mixed):
        ├── multipart/alternative  → texto puro + HTML (quando houver)
        └── anexos (application/pdf, image/png, ...)

    Args:
        remetente: E-mail da conta que envia.
        nome_remetente: Nome de exibição (ex.: "Equipe Comercial").
        destinatario: E-mail do contato.
        assunto: Assunto já personalizado.
        corpo: Corpo em texto puro já personalizado.
        anexos: Anexos pré-carregados por carregar_anexos().
        corpo_html: Versão HTML opcional do corpo.

    Returns:
        Mensagem pronta para envio.
    """
    mensagem = MIMEMultipart("mixed")
    mensagem["From"] = formataddr((nome_remetente or "", remetente))
    mensagem["To"] = destinatario
    mensagem["Subject"] = assunto
    mensagem["Date"] = formatdate(localtime=True)
    mensagem["Message-ID"] = make_msgid()

    # Texto e HTML convivem em multipart/alternative: o cliente de e-mail
    # exibe o HTML e usa o texto puro como fallback
    alternativa = MIMEMultipart("alternative")
    alternativa.attach(MIMEText(corpo, "plain", "utf-8"))
    if corpo_html:
        alternativa.attach(MIMEText(corpo_html, "html", "utf-8"))
    mensagem.attach(alternativa)

    for nome_arquivo, conteudo, tipo, subtipo in anexos or []:
        parte = MIMEBase(tipo, subtipo)
        parte.set_payload(conteudo)
        encoders.encode_base64(parte)
        parte.add_header("Content-Disposition", "attachment", filename=nome_arquivo)
        mensagem.attach(parte)

    return mensagem


class Disparador:
    """
    Envia a campanha reutilizando uma única conexão SMTP autenticada.

    Abrir uma conexão por contato é lento e faz provedores tratarem o
    tráfego como suspeito. Aqui a conexão é aberta uma vez e reaproveitada,
    com reconexão automática caso o servidor a encerre no meio do envio.

    Uso:
        with Disparador(servidor, porta, usuario, senha, "Equipe") as d:
            resultado = d.enviar(destinatario, assunto, corpo, anexos)
    """

    def __init__(
        self,
        servidor: str,
        porta: int,
        usuario: str,
        senha: str,
        nome_remetente: str = "",
        modo_teste: bool = False,
    ):
        self.servidor = servidor
        self.porta = porta
        self.usuario = usuario
        self.senha = senha
        self.nome_remetente = nome_remetente
        self.modo_teste = modo_teste
        self._smtp: smtplib.SMTP | None = None

    def __enter__(self) -> "Disparador":
        if not self.modo_teste:
            self._conectar()
        else:
            logger.warning("MODO TESTE ativo: nenhum e-mail será realmente enviado.")
        return self

    def __exit__(self, *args) -> None:
        self.desconectar()

    def _conectar(self) -> None:
        logger.info("Conectando ao servidor SMTP %s:%s...", self.servidor, self.porta)
        self._smtp = smtplib.SMTP(self.servidor, self.porta, timeout=30)
        self._smtp.starttls()
        self._smtp.login(self.usuario, self.senha)
        logger.info("Conexão SMTP estabelecida (remetente: %s).", self.usuario)

    def desconectar(self) -> None:
        """Encerra a conexão SMTP, ignorando erros de um socket já morto."""
        if self._smtp is not None:
            try:
                self._smtp.quit()
            except smtplib.SMTPException:
                pass
            self._smtp = None
            logger.info("Conexão SMTP encerrada.")

    def enviar(
        self,
        destinatario: str,
        nome: str,
        assunto: str,
        corpo: str,
        anexos: list[tuple[str, bytes, str, str]] | None = None,
        corpo_html: str | None = None,
    ) -> ResultadoEnvio:
        """
        Envia uma mensagem personalizada e devolve o resultado do envio.

        Nunca levanta exceção por falha de envio: um endereço recusado não
        pode interromper a campanha inteira. A falha é registrada no log e
        no relatório para reenvio posterior.
        """
        nomes_anexos = "; ".join(nome_arquivo for nome_arquivo, *_ in anexos or [])

        mensagem = montar_mensagem(
            self.usuario, self.nome_remetente, destinatario, assunto, corpo, anexos, corpo_html
        )

        if self.modo_teste:
            logger.info("[TESTE] Envio simulado para %s <%s> | Assunto: %s", nome, destinatario, assunto)
            return ResultadoEnvio(destinatario, nome, "simulado", "modo teste", nomes_anexos)

        try:
            self._enviar_com_reconexao(mensagem)
            logger.info("Enviado para %s <%s>.", nome, destinatario)
            return ResultadoEnvio(destinatario, nome, "enviado", "", nomes_anexos)

        except smtplib.SMTPException as erro:
            logger.error("Falha ao enviar para %s <%s>: %s", nome, destinatario, erro)
            return ResultadoEnvio(destinatario, nome, "falha", str(erro), nomes_anexos)

        except OSError as erro:  # rede indisponível, timeout, DNS
            logger.error("Erro de rede ao enviar para %s: %s", destinatario, erro)
            return ResultadoEnvio(destinatario, nome, "falha", f"rede: {erro}", nomes_anexos)

    def _enviar_com_reconexao(self, mensagem: MIMEMultipart) -> None:
        """Envia a mensagem, reabrindo a conexão uma vez se ela tiver caído."""
        try:
            self._smtp.send_message(mensagem)
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError):
            logger.warning("Conexão SMTP caiu; reconectando e tentando novamente...")
            self.desconectar()
            self._conectar()
            self._smtp.send_message(mensagem)


def aguardar_intervalo(segundos: float) -> None:
    """
    Pausa entre envios consecutivos.

    Provedores impõem limites de taxa e podem classificar rajadas como
    spam. Um intervalo curto entre mensagens mantém a campanha dentro do
    comportamento esperado.
    """
    if segundos > 0:
        time.sleep(segundos)
