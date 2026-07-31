"""Agendamento de envios recorrentes usando a biblioteca schedule."""

import logging
import re
import time
from typing import Callable

import schedule

logger = logging.getLogger("automacao_email")

_PADRAO_HORARIO = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ErroDeAgendamento(Exception):
    """Lançada quando o horário informado pelo usuário é inválido."""


def validar_horario(horario: str) -> str:
    """
    Confere se o horário está no formato 24h HH:MM esperado pela biblioteca schedule.

    Validar aqui, em vez de deixar a exceção estourar dentro do schedule,
    garante uma mensagem de erro em português e legível para o usuário.

    Raises:
        ErroDeAgendamento: Se o formato não for HH:MM (ex.: 08:00, 18:30).
    """
    if not horario or not _PADRAO_HORARIO.match(horario.strip()):
        raise ErroDeAgendamento(
            f"Horário de agendamento inválido: '{horario}'. Use o formato 24h HH:MM (ex.: 08:00, 18:30)."
        )
    return horario.strip()


def agendar_diario(horario: str, tarefa: Callable[[], None]) -> "schedule.Job":
    """
    Agenda 'tarefa' para rodar todos os dias no horário informado.

    Args:
        horario: Horário no formato 24h HH:MM, definido pelo usuário.
        tarefa: Função sem argumentos a ser executada no horário agendado.

    Returns:
        O job criado pela biblioteca schedule (útil para cancelamento/testes).
    """
    validar_horario(horario)
    job = schedule.every().day.at(horario).do(tarefa)
    logger.info("Envio agendado para todos os dias às %s.", horario)
    return job


def executar_agendador(intervalo_verificacao: int = 30) -> None:
    """
    Mantém o processo vivo, disparando as tarefas agendadas em seus horários.

    Verifica periodicamente (a cada 'intervalo_verificacao' segundos) se
    algum agendamento está pendente. Roda até ser interrompido (Ctrl+C).

    Args:
        intervalo_verificacao: Intervalo entre checagens, em segundos.
    """
    logger.info("Agendador em execução — pressione Ctrl+C para interromper.")
    while True:
        schedule.run_pending()
        time.sleep(intervalo_verificacao)
