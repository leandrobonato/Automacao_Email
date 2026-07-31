"""Personalização do texto do e-mail a partir das colunas da lista de contatos."""

import logging
from string import Formatter

logger = logging.getLogger("automacao_email")

_formatador = Formatter()


class ErroDeTemplate(Exception):
    """Lançada quando o modelo usa variáveis que a lista de contatos não possui."""


def extrair_variaveis(texto: str) -> set[str]:
    """
    Retorna os nomes das variáveis usadas no modelo.

    Exemplo: "Olá {nome}, da {empresa}" -> {"nome", "empresa"}
    """
    return {
        campo
        for _, campo, _, _ in _formatador.parse(texto)
        if campo
    }


def validar_template(texto: str, colunas_disponiveis) -> None:
    """
    Verifica, ANTES do disparo, se o modelo só usa variáveis existentes.

    Falhar aqui evita o pior cenário de uma campanha: descobrir no meio do
    envio que o modelo referencia uma coluna inexistente, com metade dos
    contatos já tendo recebido a mensagem.

    Raises:
        ErroDeTemplate: Se houver variável sem coluna correspondente.
    """
    disponiveis = set(colunas_disponiveis) | {"primeiro_nome"}
    desconhecidas = extrair_variaveis(texto) - disponiveis
    if desconhecidas:
        raise ErroDeTemplate(
            f"O modelo usa variável(is) que não existe(m) na lista de contatos: "
            f"{', '.join(sorted(desconhecidas))}. "
            f"Disponíveis: {', '.join(sorted(disponiveis))}."
        )


def personalizar(texto: str, variaveis: dict) -> str:
    """
    Substitui os marcadores {variavel} pelos dados do contato.

    Args:
        texto: Modelo com marcadores, ex.: "Olá {primeiro_nome}, tudo bem?".
        variaveis: Dados do contato (ver contacts.variaveis_do_contato).

    Returns:
        Texto final, pronto para envio.

    Raises:
        ErroDeTemplate: Se o modelo usar uma variável ausente no contato.
    """
    try:
        return _formatador.vformat(texto, (), variaveis)
    except KeyError as erro:
        raise ErroDeTemplate(f"Variável {erro} não encontrada para este contato.") from erro
