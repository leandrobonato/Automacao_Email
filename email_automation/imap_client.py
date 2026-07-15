"""Cliente IMAP: conexão, busca de e-mails não lidos e marcação como lido."""

import email
import imaplib
import logging
from email.header import decode_header
from email.message import Message

logger = logging.getLogger("automacao_email")


def decodificar_cabecalho(valor: str) -> str:
    """
    Decodifica cabeçalhos de e-mail codificados (RFC 2047).

    Converte valores como '=?UTF-8?B?UmVsYXTDs3Jpbw==?=' para texto
    legível ('Relatório'), lidando com múltiplos encodings no mesmo campo.
    """
    if not valor:
        return ""
    partes = []
    for texto, charset in decode_header(valor):
        if isinstance(texto, bytes):
            partes.append(texto.decode(charset or "utf-8", errors="replace"))
        else:
            partes.append(texto)
    return "".join(partes)


class ClienteIMAP:
    """
    Encapsula a comunicação com o servidor IMAP.

    Uso como gerenciador de contexto garante que a conexão seja
    encerrada corretamente mesmo em caso de erro:

        with ClienteIMAP(servidor, porta, email, senha) as cliente:
            for uid, mensagem in cliente.buscar_nao_lidos():
                ...
                cliente.marcar_como_lido(uid)
    """

    def __init__(self, servidor: str, porta: int, usuario: str, senha: str):
        self.servidor = servidor
        self.porta = porta
        self.usuario = usuario
        self.senha = senha
        self._conexao: imaplib.IMAP4_SSL | None = None

    def __enter__(self) -> "ClienteIMAP":
        self.conectar()
        return self

    def __exit__(self, *args) -> None:
        self.desconectar()

    def conectar(self) -> None:
        """Abre conexão segura (SSL) e autentica no servidor IMAP."""
        logger.info("Conectando ao servidor IMAP %s:%s...", self.servidor, self.porta)
        self._conexao = imaplib.IMAP4_SSL(self.servidor, self.porta)
        self._conexao.login(self.usuario, self.senha)
        self._conexao.select("INBOX")
        logger.info("Conexão IMAP estabelecida e caixa de entrada selecionada.")

    def desconectar(self) -> None:
        """Encerra a sessão IMAP com segurança."""
        if self._conexao is not None:
            try:
                self._conexao.close()
                self._conexao.logout()
            except imaplib.IMAP4.error:
                pass
            self._conexao = None
            logger.info("Conexão IMAP encerrada.")

    def buscar_nao_lidos(self) -> list[tuple[bytes, Message]]:
        """
        Busca todos os e-mails não lidos da caixa de entrada.

        A leitura usa BODY.PEEK, que NÃO marca a mensagem como lida —
        a marcação só ocorre após o processamento bem-sucedido, via
        marcar_como_lido(). Assim, nenhuma mensagem é perdida se a
        aplicação falhar no meio do processamento.

        Returns:
            Lista de tuplas (uid, mensagem) dos e-mails não lidos.
        """
        status, dados = self._conexao.uid("SEARCH", None, "UNSEEN")
        if status != "OK":
            logger.error("Falha ao buscar e-mails não lidos: %s", status)
            return []

        uids = dados[0].split()
        logger.info("%d e-mail(s) não lido(s) encontrado(s).", len(uids))

        mensagens = []
        for uid in uids:
            status, dados = self._conexao.uid("FETCH", uid, "(BODY.PEEK[])")
            if status != "OK" or not dados or dados[0] is None:
                logger.warning("Não foi possível baixar o e-mail UID %s.", uid.decode())
                continue
            mensagem = email.message_from_bytes(dados[0][1])
            mensagens.append((uid, mensagem))
        return mensagens

    def marcar_como_lido(self, uid: bytes) -> None:
        """Adiciona a flag \\Seen à mensagem, marcando-a como lida."""
        self._conexao.uid("STORE", uid, "+FLAGS", "(\\Seen)")
        logger.debug("E-mail UID %s marcado como lido.", uid.decode())
