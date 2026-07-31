"""Orquestração da campanha: junta lista de contatos, modelo, anexos e envio."""

import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import Configuracao
from .contacts import carregar_contatos, variaveis_do_contato
from .dispatcher import Disparador, ResultadoEnvio, aguardar_intervalo, carregar_anexos
from .template import personalizar, validar_template

logger = logging.getLogger("automacao_email")

# Coluna opcional na lista para anexar arquivos específicos de cada contato
COLUNA_ANEXO = "anexo"


def _anexos_do_contato(variaveis: dict) -> list[str]:
    """Extrai da linha do contato os caminhos de anexo individuais (separados por ';')."""
    valor = variaveis.get(COLUNA_ANEXO, "").strip()
    return [caminho.strip() for caminho in valor.split(";") if caminho.strip()]


def salvar_relatorio(resultados: list[ResultadoEnvio], pasta: Path, prefixo: str = "disparo") -> Path:
    """
    Grava o relatório de envio em CSV, via pandas.

    O relatório é a prova de entrega e a base para reenvio: basta filtrar
    as linhas com status 'falha' e usá-las como nova lista.

    Args:
        resultados: Resultados de envio a registrar.
        pasta: Diretório onde o CSV será gravado.
        prefixo: Prefixo do nome do arquivo (ex.: "disparo", "relatorio_diario").

    Returns:
        Caminho do arquivo CSV gerado.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{prefixo}_{datetime.now():%Y%m%d_%H%M%S}.csv"

    df = pd.DataFrame([resultado.__dict__ for resultado in resultados])
    df.to_csv(destino, index=False, encoding="utf-8-sig")

    logger.info("Relatório salvo em: %s", destino)
    return destino


def executar_campanha(
    config: Configuracao,
    caminho_contatos: str,
    assunto: str,
    corpo: str,
    corpo_html: str | None = None,
    anexos: list[str] | None = None,
    modo_teste: bool = False,
    limite: int | None = None,
) -> list[ResultadoEnvio]:
    """
    Executa uma campanha completa de disparo personalizado.

    Etapas: carrega e limpa a lista → valida o modelo contra as colunas
    disponíveis → carrega os anexos → envia contato a contato, personalizando
    assunto e corpo → grava o relatório.

    O modelo é validado ANTES do primeiro envio: um erro de variável derruba
    a campanha com zero mensagens enviadas, em vez de metade.

    Args:
        config: Configuração da aplicação (servidor, credenciais, intervalos).
        caminho_contatos: Arquivo .csv/.xlsx com a lista.
        assunto: Modelo do assunto (aceita variáveis, ex.: "Proposta — {empresa}").
        corpo: Modelo do corpo em texto puro.
        corpo_html: Modelo do corpo em HTML (opcional).
        anexos: Anexos enviados a todos os contatos.
        modo_teste: Se True, simula os envios sem conectar ao SMTP.
        limite: Envia apenas para os N primeiros contatos (útil em validação).

    Returns:
        Lista de ResultadoEnvio, um por contato processado.
    """
    contatos = carregar_contatos(caminho_contatos)

    # Falha rápida: valida o modelo contra as colunas reais da lista
    colunas = list(contatos.columns)
    validar_template(assunto, colunas)
    validar_template(corpo, colunas)
    if corpo_html:
        validar_template(corpo_html, colunas)

    if limite is not None and limite > 0:
        contatos = contatos.head(limite)
        logger.info("Limite aplicado: apenas os %d primeiro(s) contato(s).", len(contatos))

    anexos_fixos = carregar_anexos(list(anexos or []))

    total = len(contatos)
    logger.info(
        "=== Campanha iniciada: %d destinatário(s), %d anexo(s) fixo(s)%s ===",
        total,
        len(anexos_fixos),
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

        for posicao, (_, contato) in enumerate(contatos.iterrows(), start=1):
            variaveis = variaveis_do_contato(contato)
            destinatario = variaveis["email"]
            nome = variaveis["nome"]

            logger.info("[%d/%d] Preparando envio para %s <%s>...", posicao, total, nome, destinatario)

            try:
                assunto_final = personalizar(assunto, variaveis)
                corpo_final = personalizar(corpo, variaveis)
                html_final = personalizar(corpo_html, variaveis) if corpo_html else None

                # Anexos fixos da campanha + anexo individual da coluna 'anexo'
                anexos_contato = anexos_fixos
                individuais = _anexos_do_contato(variaveis)
                if individuais:
                    anexos_contato = anexos_fixos + carregar_anexos(individuais)

                resultado = disparador.enviar(
                    destinatario, nome, assunto_final, corpo_final, anexos_contato, html_final
                )

            except Exception as erro:
                # Falha na personalização ou em anexo individual: registra e segue
                logger.error("Erro ao preparar e-mail para %s: %s", destinatario, erro)
                resultado = ResultadoEnvio(destinatario, nome, "falha", str(erro))

            resultados.append(resultado)

            if posicao < total:
                aguardar_intervalo(config.intervalo_envio_segundos)

    enviados = sum(1 for r in resultados if r.status in ("enviado", "simulado"))
    falhas = sum(1 for r in resultados if r.status == "falha")
    logger.info("=== Campanha concluída: %d enviado(s), %d falha(s). ===", enviados, falhas)

    salvar_relatorio(resultados, config.pasta_relatorios)
    return resultados
