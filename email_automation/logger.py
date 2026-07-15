"""Configuração centralizada de logging da aplicação."""

import logging
import sys
from pathlib import Path


def configurar_logger(pasta_logs: str = "logs", nivel: int = logging.INFO) -> logging.Logger:
    """
    Configura e retorna o logger da aplicação.

    Grava os registros simultaneamente em arquivo (logs/automacao.log)
    e no console, com data, nível e origem de cada evento.

    Args:
        pasta_logs: Diretório onde o arquivo de log será criado.
        nivel: Nível mínimo de log (padrão: INFO).

    Returns:
        Logger configurado, pronto para uso em toda a aplicação.
    """
    Path(pasta_logs).mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("automacao_email")
    logger.setLevel(nivel)

    # Evita handlers duplicados quando a função é chamada mais de uma vez
    if logger.handlers:
        return logger

    formato = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%d/%m/%Y %H:%M:%S",
    )

    arquivo = logging.FileHandler(Path(pasta_logs) / "automacao.log", encoding="utf-8")
    arquivo.setFormatter(formato)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formato)

    logger.addHandler(arquivo)
    logger.addHandler(console)
    return logger
