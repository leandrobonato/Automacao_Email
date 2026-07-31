"""Relatório diário: formata o e-mail em HTML direto no Python e envia com anexo PDF."""

import logging
from datetime import datetime
from pathlib import Path

from .campaign import salvar_relatorio
from .config import Configuracao
from .dispatcher import Disparador, ErroDeAnexo, ResultadoEnvio, aguardar_intervalo, carregar_anexos

logger = logging.getLogger("automacao_email")

# Paleta usada na formatação do e-mail (evita repetir cores "mágicas" no HTML)
_COR_PRIMARIA = "#1f4e5f"
_COR_FUNDO = "#f4f6f7"
_COR_TEXTO = "#2c3e50"
_COR_BORDA = "#dfe6e9"


class ErroDeRelatorio(Exception):
    """Lançada quando a configuração do relatório diário é inválida."""


def _linha_indicador(chave: str, valor: str) -> str:
    """Gera uma linha <tr> da tabela de indicadores do relatório."""
    return (
        f'<tr>'
        f'<td style="padding:8px 12px;border-bottom:1px solid {_COR_BORDA};color:{_COR_TEXTO};">{chave}</td>'
        f'<td style="padding:8px 12px;border-bottom:1px solid {_COR_BORDA};color:{_COR_TEXTO};'
        f'font-weight:600;text-align:right;">{valor}</td>'
        f'</tr>'
    )


def montar_corpo_html(
    titulo: str,
    data_referencia: str,
    mensagem: str,
    indicadores: dict[str, str] | None = None,
    nome_anexo: str = "",
) -> str:
    """
    Monta o corpo HTML do relatório inteiramente em Python (sem template externo).

    O e-mail usa layout baseado em tabelas com estilos inline, a forma mais
    compatível entre clientes de e-mail (Gmail, Outlook, Apple Mail), já que
    muitos deles ignoram blocos <style> no <head>.

    Args:
        titulo: Título exibido no cabeçalho do e-mail.
        data_referencia: Data do relatório, já formatada (ex.: "15/07/2026").
        mensagem: Texto explicativo, pode ter múltiplos parágrafos (separados por \\n\\n).
        indicadores: Pares chave/valor exibidos como tabela de métricas (opcional).
        nome_anexo: Nome do arquivo PDF anexado, citado no rodapé (opcional).

    Returns:
        Documento HTML completo, pronto para envio.
    """
    paragrafos_html = "".join(
        f'<p style="margin:0 0 12px 0;color:{_COR_TEXTO};font-size:14px;line-height:1.6;">{paragrafo}</p>'
        for paragrafo in mensagem.strip().split("\n\n")
        if paragrafo.strip()
    )

    tabela_indicadores = ""
    if indicadores:
        linhas = "".join(_linha_indicador(chave, valor) for chave, valor in indicadores.items())
        tabela_indicadores = f"""
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
               style="margin-top:8px;border:1px solid {_COR_BORDA};border-radius:6px;overflow:hidden;">
          {linhas}
        </table>
        """

    nota_anexo = (
        f'<p style="margin:16px 0 0 0;color:#7f8c8d;font-size:13px;">📎 Anexo: {nome_anexo}</p>'
        if nome_anexo
        else ""
    )

    return f"""\
<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background-color:{_COR_FUNDO};font-family:Arial,Helvetica,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{_COR_FUNDO};padding:24px 0;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellpadding="0" cellspacing="0"
               style="background-color:#ffffff;border-radius:8px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.08);">
          <tr>
            <td style="background-color:{_COR_PRIMARIA};padding:24px 32px;">
              <h1 style="margin:0;color:#ffffff;font-size:20px;">{titulo}</h1>
              <p style="margin:4px 0 0 0;color:#cfe3e8;font-size:13px;">{data_referencia}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 32px;">
              {paragrafos_html}
              {tabela_indicadores}
              {nota_anexo}
            </td>
          </tr>
          <tr>
            <td style="padding:16px 32px;background-color:{_COR_FUNDO};border-top:1px solid {_COR_BORDA};">
              <p style="margin:0;color:#95a5a6;font-size:12px;">
                Mensagem enviada automaticamente pelo sistema de Automação de E-mail.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def montar_corpo_texto(
    titulo: str,
    data_referencia: str,
    mensagem: str,
    indicadores: dict[str, str] | None = None,
    nome_anexo: str = "",
) -> str:
    """Monta a versão em texto puro do relatório (fallback para clientes sem HTML)."""
    linhas = [titulo, data_referencia, "", mensagem.strip()]
    if indicadores:
        linhas.append("")
        linhas.extend(f"{chave}: {valor}" for chave, valor in indicadores.items())
    if nome_anexo:
        linhas.extend(["", f"Anexo: {nome_anexo}"])
    linhas.extend(["", "--", "Mensagem enviada automaticamente."])
    return "\n".join(linhas)


def enviar_relatorio(
    config: Configuracao,
    destinatarios: list[str],
    caminho_pdf: str,
    titulo: str | None = None,
    mensagem: str | None = None,
    indicadores: dict[str, str] | None = None,
    modo_teste: bool = False,
) -> list[ResultadoEnvio]:
    """
    Monta e envia o relatório diário (HTML + anexo PDF) para os destinatários.

    Reaproveita a mesma conexão SMTP (via Disparador) para todos os
    destinatários e grava um relatório de entrega, exatamente como o
    disparador de campanhas.

    Args:
        config: Configuração da aplicação.
        destinatarios: Lista de e-mails que devem receber o relatório.
        caminho_pdf: Caminho do arquivo PDF a anexar.
        titulo: Título do e-mail (padrão: config.relatorio_titulo).
        mensagem: Texto do corpo (padrão: config.relatorio_mensagem).
        indicadores: Métricas exibidas como tabela no corpo (opcional).
        modo_teste: Se True, monta as mensagens mas não envia de fato.

    Returns:
        Lista de ResultadoEnvio, um por destinatário.

    Raises:
        ErroDeRelatorio: Se não houver destinatários ou o anexo não for um PDF.
        ErroDeAnexo: Se o arquivo do relatório não existir no caminho informado.
    """
    if not destinatarios:
        raise ErroDeRelatorio(
            "Nenhum destinatário definido. Use --destinatarios ou preencha "
            "'destinatarios' na seção [relatorio] do config.ini."
        )

    arquivo_pdf = Path(caminho_pdf)
    if arquivo_pdf.suffix.lower() != ".pdf":
        raise ErroDeRelatorio(f"O relatório diário exige um anexo .pdf; recebido: '{caminho_pdf}'.")

    anexos = carregar_anexos([caminho_pdf])

    titulo = titulo or config.relatorio_titulo
    mensagem = mensagem or config.relatorio_mensagem
    data_referencia = datetime.now().strftime("%d/%m/%Y %H:%M")
    assunto = f"{titulo} — {datetime.now():%d/%m/%Y}"

    corpo_html = montar_corpo_html(titulo, data_referencia, mensagem, indicadores, arquivo_pdf.name)
    corpo_texto = montar_corpo_texto(titulo, data_referencia, mensagem, indicadores, arquivo_pdf.name)

    logger.info(
        "=== Relatório diário: %d destinatário(s), anexo '%s'%s ===",
        len(destinatarios),
        arquivo_pdf.name,
        " [MODO TESTE]" if modo_teste else "",
    )

    resultados: list[ResultadoEnvio] = []

    with Disparador(
        config.smtp_servidor,
        config.smtp_porta,
        config.email,
        config.senha,
        config.nome_remetente,
        modo_teste,
    ) as disparador:
        total = len(destinatarios)
        for posicao, destinatario in enumerate(destinatarios, start=1):
            logger.info("[%d/%d] Enviando relatório para %s...", posicao, total, destinatario)
            resultado = disparador.enviar(destinatario, destinatario, assunto, corpo_texto, anexos, corpo_html)
            resultados.append(resultado)

            if posicao < total:
                aguardar_intervalo(config.intervalo_envio_segundos)

    enviados = sum(1 for r in resultados if r.status in ("enviado", "simulado"))
    falhas = sum(1 for r in resultados if r.status == "falha")
    logger.info("=== Relatório diário concluído: %d enviado(s), %d falha(s). ===", enviados, falhas)

    salvar_relatorio(resultados, config.pasta_relatorios, prefixo="relatorio_diario")
    return resultados
