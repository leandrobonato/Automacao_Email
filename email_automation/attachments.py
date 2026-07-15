"""Extração e salvamento de anexos importantes das mensagens."""

import logging
import re
from email.message import Message
from pathlib import Path

from .imap_client import decodificar_cabecalho

logger = logging.getLogger("automacao_email")


def _sanitizar_nome(nome: str) -> str:
    """
    Remove caracteres inválidos/perigosos do nome do arquivo.

    Impede path traversal (ex.: '../../arquivo') e caracteres proibidos
    no Windows, mantendo apenas o nome-base do arquivo.
    """
    nome = Path(nome).name  # descarta qualquer caminho embutido
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome)
    return nome.strip(". ") or "anexo_sem_nome"


def _caminho_disponivel(pasta: Path, nome: str) -> Path:
    """
    Retorna um caminho que não sobrescreve arquivos existentes.

    Se 'relatorio.pdf' já existir, gera 'relatorio (1).pdf', e assim por diante.
    """
    destino = pasta / nome
    contador = 1
    while destino.exists():
        destino = pasta / f"{Path(nome).stem} ({contador}){Path(nome).suffix}"
        contador += 1
    return destino


def baixar_anexos_importantes(
    mensagem: Message,
    pasta_destino: Path,
    extensoes_permitidas: tuple,
    tamanho_maximo_bytes: int,
) -> list[Path]:
    """
    Percorre a mensagem e salva os anexos considerados importantes.

    Um anexo é considerado importante quando sua extensão consta na
    lista configurada (ex.: .pdf, .xlsx) e seu tamanho não excede o
    limite definido. Os demais são ignorados e registrados no log.

    Args:
        mensagem: E-mail já parseado (email.message.Message).
        pasta_destino: Diretório onde os anexos serão gravados.
        extensoes_permitidas: Extensões aceitas, em minúsculas (ex.: ('.pdf',)).
        tamanho_maximo_bytes: Tamanho máximo aceito por anexo.

    Returns:
        Lista dos caminhos dos arquivos salvos.
    """
    pasta_destino.mkdir(parents=True, exist_ok=True)
    salvos: list[Path] = []

    for parte in mensagem.walk():
        if parte.get_content_maintype() == "multipart":
            continue
        if "attachment" not in str(parte.get("Content-Disposition", "")).lower():
            continue

        nome_original = decodificar_cabecalho(parte.get_filename() or "")
        if not nome_original:
            continue

        nome = _sanitizar_nome(nome_original)
        extensao = Path(nome).suffix.lower()

        if extensoes_permitidas and extensao not in extensoes_permitidas:
            logger.info("Anexo ignorado (extensão não permitida): %s", nome)
            continue

        conteudo = parte.get_payload(decode=True)
        if not conteudo:
            logger.warning("Anexo vazio ou ilegível: %s", nome)
            continue

        if len(conteudo) > tamanho_maximo_bytes:
            logger.info(
                "Anexo ignorado (%.1f MB excede o limite): %s",
                len(conteudo) / (1024 * 1024),
                nome,
            )
            continue

        destino = _caminho_disponivel(pasta_destino, nome)
        destino.write_bytes(conteudo)
        salvos.append(destino)
        logger.info("Anexo salvo: %s (%.1f KB)", destino, len(conteudo) / 1024)

    return salvos
