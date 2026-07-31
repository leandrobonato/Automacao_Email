"""Leitura, validação e limpeza da lista de contatos (CSV com pandas, Excel com openpyxl)."""

import logging
import re
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pandas as pd

logger = logging.getLogger("automacao_email")

# Colunas mínimas que a lista precisa conter
COLUNAS_OBRIGATORIAS = ("nome", "email")

# Validação pragmática de e-mail: algo@dominio.tld, sem espaços
PADRAO_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


class ErroDeContatos(Exception):
    """Lançada quando a lista de contatos está ausente ou é inválida."""


def _formatar_celula(valor) -> str | None:
    """
    Converte o valor bruto de uma célula do Excel em texto pronto para exibição.

    O openpyxl devolve o tipo nativo de cada célula (datetime, float, bool...).
    Sem esse tratamento, uma data apareceria como "2026-07-15 00:00:00" no
    corpo do e-mail, e um CEP como "01310.0" (float perdendo o zero à
    esquerda) — os dois problemas clássicos de ler planilhas sem cuidado.
    """
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y") if valor.time() == datetime.min.time() else valor.strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def _ler_xlsx_com_openpyxl(caminho: Path) -> pd.DataFrame:
    """
    Lê a planilha diretamente com openpyxl (sem o parser de Excel do pandas).

    Usa modo somente leitura (read_only), que mantém baixo uso de memória
    mesmo em planilhas com centenas ou milhares de linhas: as linhas são
    lidas uma a uma via iterador, sem carregar a planilha inteira em memória.
    """
    try:
        pasta_trabalho = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
    except Exception as erro:
        raise ErroDeContatos(f"Não foi possível abrir a planilha '{caminho}': {erro}") from erro

    try:
        planilha = pasta_trabalho.active
        linhas = planilha.iter_rows(values_only=True)
        cabecalho = next(linhas, None)
        if not cabecalho:
            raise ErroDeContatos(f"A planilha '{caminho}' está vazia.")

        colunas = [str(valor) if valor is not None else f"coluna_{indice}" for indice, valor in enumerate(cabecalho)]
        registros = [
            {coluna: _formatar_celula(valor) for coluna, valor in zip(colunas, linha)}
            for linha in linhas
            if linha and any(valor is not None for valor in linha)
        ]
    finally:
        pasta_trabalho.close()

    return pd.DataFrame(registros, columns=colunas)


def _ler_arquivo(caminho: Path) -> pd.DataFrame:
    """Lê a lista de contatos conforme a extensão do arquivo (CSV ou Excel)."""
    extensao = caminho.suffix.lower()

    if extensao == ".csv":
        # utf-8-sig remove o BOM que o Excel insere ao exportar CSV
        return pd.read_csv(caminho, dtype=str, encoding="utf-8-sig", sep=None, engine="python")

    if extensao in (".xlsx", ".xlsm"):
        return _ler_xlsx_com_openpyxl(caminho)

    raise ErroDeContatos(
        f"Formato de lista não suportado: '{extensao}'. Use .csv, .xlsx ou .xlsm "
        "(o formato antigo .xls não é suportado; salve como .xlsx)."
    )


def carregar_contatos(caminho: str) -> pd.DataFrame:
    """
    Carrega a lista de contatos e devolve um DataFrame pronto para o disparo.

    A limpeza aplicada remove os problemas típicos de planilhas mantidas à mão:
    linhas em branco, espaços sobrando, e-mails repetidos e endereços inválidos.
    Cada etapa é registrada no log para que o operador saiba exatamente o que
    foi descartado e por quê.

    Colunas obrigatórias: 'nome' e 'email'. Quaisquer colunas extras (empresa,
    cidade, valor...) ficam disponíveis como variáveis de personalização.

    Args:
        caminho: Caminho do arquivo .csv (lido com pandas) ou .xlsx/.xlsm (lido
            diretamente com openpyxl, preservando datas e números formatados).

    Returns:
        DataFrame com os contatos válidos, colunas normalizadas em minúsculas.

    Raises:
        ErroDeContatos: Se o arquivo não existir, o formato não for suportado,
            faltarem colunas obrigatórias ou não restar nenhum contato válido.
    """
    arquivo = Path(caminho)
    if not arquivo.exists():
        raise ErroDeContatos(
            f"Lista de contatos não encontrada: '{caminho}'. "
            "Use 'contatos.example.csv' como modelo."
        )

    try:
        df = _ler_arquivo(arquivo)
    except ErroDeContatos:
        raise
    except Exception as erro:
        raise ErroDeContatos(f"Não foi possível ler '{caminho}': {erro}") from erro

    # Normaliza os nomes das colunas: "  Nome Completo " -> "nome_completo"
    df.columns = [str(coluna).strip().lower().replace(" ", "_") for coluna in df.columns]

    faltantes = [coluna for coluna in COLUNAS_OBRIGATORIAS if coluna not in df.columns]
    if faltantes:
        raise ErroDeContatos(
            f"A lista '{caminho}' não possui a(s) coluna(s) obrigatória(s): {', '.join(faltantes)}. "
            f"Colunas encontradas: {', '.join(df.columns) or '(nenhuma)'}."
        )

    total_inicial = len(df)

    # Remove linhas totalmente vazias e limpa espaços de todas as células
    df = df.dropna(how="all")
    for coluna in df.columns:
        df[coluna] = df[coluna].astype("string").str.strip()

    df = df.dropna(subset=["email"])
    df = df[df["email"] != ""]
    df["email"] = df["email"].str.lower()

    # Descarta e-mails malformados, registrando quais foram
    validos = df["email"].str.match(PADRAO_EMAIL).fillna(False)
    for email_invalido in df.loc[~validos, "email"]:
        logger.warning("Contato ignorado (e-mail inválido): %s", email_invalido)
    df = df[validos]

    # Remove duplicatas mantendo a primeira ocorrência
    duplicados = int(df["email"].duplicated().sum())
    if duplicados:
        logger.warning("%d contato(s) duplicado(s) removido(s) da lista.", duplicados)
    df = df.drop_duplicates(subset=["email"], keep="first")

    # Nome vazio não impede o envio: vira um tratamento genérico
    df["nome"] = df["nome"].fillna("").replace("", "Prezado(a)")

    df = df.reset_index(drop=True)

    if df.empty:
        raise ErroDeContatos(
            f"Nenhum contato válido em '{caminho}' (a lista tinha {total_inicial} linha(s))."
        )

    logger.info(
        "Lista carregada: %d contato(s) válido(s) de %d linha(s) em '%s'.",
        len(df),
        total_inicial,
        caminho,
    )
    logger.info("Variáveis disponíveis para personalização: %s", ", ".join(df.columns))
    return df


def variaveis_do_contato(contato: pd.Series) -> dict:
    """
    Converte uma linha do DataFrame no dicionário usado na personalização.

    Valores ausentes viram string vazia — assim um campo em branco na planilha
    não injeta o texto "nan" no corpo do e-mail enviado ao cliente.
    """
    variaveis = {}
    for chave, valor in contato.items():
        variaveis[str(chave)] = "" if pd.isna(valor) else str(valor)

    # Primeiro nome é o campo mais usado em saudações ("Olá, Maria")
    nome_completo = variaveis.get("nome", "").strip()
    variaveis["primeiro_nome"] = nome_completo.split()[0] if nome_completo else ""
    return variaveis
