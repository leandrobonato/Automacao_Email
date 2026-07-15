"""Envio da resposta automática de confirmação ("Recebido") via SMTP."""

import logging
import smtplib
from email.message import EmailMessage, Message
from email.utils import make_msgid, parseaddr

from .imap_client import decodificar_cabecalho

logger = logging.getLogger("automacao_email")

# Remetentes que nunca devem receber resposta automática (evita loops)
REMETENTES_IGNORADOS = ("no-reply", "noreply", "nao-responda", "mailer-daemon", "postmaster")


def deve_responder(mensagem: Message, email_proprio: str) -> bool:
    """
    Decide se a mensagem deve receber a confirmação automática.

    Regras de proteção contra loops de resposta:
    - Não responde a mensagens automáticas (cabeçalho Auto-Submitted);
    - Não responde a endereços do tipo no-reply/mailer-daemon;
    - Não responde a e-mails enviados pela própria conta.
    """
    auto_submitted = str(mensagem.get("Auto-Submitted", "")).lower()
    if auto_submitted and auto_submitted != "no":
        logger.info("Resposta suprimida: mensagem automática (Auto-Submitted).")
        return False

    _, remetente = parseaddr(str(mensagem.get("From", "")))
    remetente = remetente.lower()

    if not remetente:
        logger.info("Resposta suprimida: remetente ausente ou inválido.")
        return False

    if remetente == email_proprio.lower():
        logger.info("Resposta suprimida: e-mail enviado pela própria conta.")
        return False

    if any(padrao in remetente for padrao in REMETENTES_IGNORADOS):
        logger.info("Resposta suprimida: remetente no-reply (%s).", remetente)
        return False

    return True


def enviar_confirmacao(
    servidor: str,
    porta: int,
    usuario: str,
    senha: str,
    mensagem_original: Message,
    texto_resposta: str,
    anexos_salvos: list | None = None,
) -> bool:
    """
    Envia a resposta "Recebido" ao remetente da mensagem original.

    A resposta é encadeada corretamente na conversa (cabeçalhos
    In-Reply-To e References) e lista os anexos que foram armazenados.

    Args:
        servidor: Host SMTP (ex.: smtp.gmail.com).
        porta: Porta SMTP com STARTTLS (ex.: 587).
        usuario: E-mail da conta autenticada.
        senha: Senha (de aplicativo) da conta.
        mensagem_original: E-mail recebido que será respondido.
        texto_resposta: Corpo da confirmação.
        anexos_salvos: Caminhos dos anexos baixados (opcional).

    Returns:
        True se a resposta foi enviada; False caso contrário.
    """
    if not deve_responder(mensagem_original, usuario):
        return False

    # Prioriza Reply-To; se ausente, usa o From
    _, destinatario = parseaddr(
        str(mensagem_original.get("Reply-To") or mensagem_original.get("From"))
    )

    assunto_original = decodificar_cabecalho(str(mensagem_original.get("Subject", ""))) or "(sem assunto)"
    assunto = assunto_original if assunto_original.lower().startswith("re:") else f"Re: {assunto_original}"

    corpo = texto_resposta
    if anexos_salvos:
        lista = "\n".join(f"  - {caminho.name}" for caminho in anexos_salvos)
        corpo += f"\n\nAnexo(s) recebido(s) e armazenado(s):\n{lista}"
    corpo += "\n\n--\nMensagem enviada automaticamente. Não é necessário responder."

    resposta = EmailMessage()
    resposta["From"] = usuario
    resposta["To"] = destinatario
    resposta["Subject"] = assunto
    resposta["Message-ID"] = make_msgid()
    resposta["Auto-Submitted"] = "auto-replied"

    # Mantém a resposta no mesmo encadeamento (thread) da conversa
    message_id_original = mensagem_original.get("Message-ID")
    if message_id_original:
        resposta["In-Reply-To"] = message_id_original
        referencias = mensagem_original.get("References", "")
        resposta["References"] = f"{referencias} {message_id_original}".strip()

    resposta.set_content(corpo)

    logger.info("Enviando confirmação para %s...", destinatario)
    with smtplib.SMTP(servidor, porta, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(usuario, senha)
        smtp.send_message(resposta)

    logger.info("Confirmação enviada com sucesso para %s.", destinatario)
    return True
