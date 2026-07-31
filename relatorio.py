"""
Relatório Diário — ponto de entrada do envio agendado de relatórios em PDF.

Formata o corpo do e-mail em HTML diretamente em Python (sem template
externo), anexa um PDF e envia aos destinatários configurados. Pode ser
disparado uma única vez ou agendado para rodar todos os dias no horário
definido pelo usuário, usando a biblioteca `schedule`.

Uso:
    # Envia uma vez, imediatamente
    python relatorio.py --pdf relatorios/fechamento.pdf --destinatarios diretoria@empresa.com

    # Agenda o envio diário às 08:00 (fica em execução; Ctrl+C para parar)
    python relatorio.py --pdf relatorios/fechamento.pdf --agendar 08:00

    # Agenda às 08:00 E já envia uma vez agora, ao iniciar
    python relatorio.py --pdf relatorios/fechamento.pdf --agendar 08:00 --enviar-ao-iniciar

    # Com indicadores exibidos no corpo do e-mail
    python relatorio.py --pdf vendas.pdf --indicador "Pedidos=128" --indicador "Faturamento=R$ 42.500"
"""

import argparse
import sys

from email_automation.config import ErroDeConfiguracao, carregar_configuracao
from email_automation.dispatcher import ErroDeAnexo
from email_automation.logger import configurar_logger
from email_automation.report import ErroDeRelatorio, enviar_relatorio
from email_automation.scheduler import ErroDeAgendamento, agendar_diario, executar_agendador, validar_horario

logger = configurar_logger()


def _analisar_indicadores(pares: list[str] | None) -> dict[str, str]:
    """Converte argumentos '--indicador Chave=Valor' em um dicionário ordenado."""
    indicadores = {}
    for par in pares or []:
        if "=" not in par:
            raise ErroDeRelatorio(f"Indicador inválido: '{par}'. Use o formato Chave=Valor.")
        chave, valor = par.split("=", 1)
        indicadores[chave.strip()] = valor.strip()
    return indicadores


def _ler_mensagem(args) -> str | None:
    """Resolve o texto do corpo a partir de --mensagem ou --mensagem-arquivo."""
    if args.mensagem_arquivo:
        return open(args.mensagem_arquivo, encoding="utf-8").read()
    return args.mensagem


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Envia (ou agenda) o relatório diário em HTML com anexo PDF.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", default="config.ini", help="Arquivo de configuração (padrão: config.ini)")
    parser.add_argument("--pdf", help="Caminho do PDF a anexar (padrão: relatorio.pdf_padrao no config.ini)")
    parser.add_argument(
        "--destinatarios",
        help="E-mails separados por vírgula (padrão: relatorio.destinatarios no config.ini)",
    )
    parser.add_argument("--titulo", help="Título do e-mail (padrão: relatorio.titulo no config.ini)")
    parser.add_argument("--mensagem", help="Texto do corpo (parágrafos separados por linha em branco)")
    parser.add_argument("--mensagem-arquivo", help="Arquivo .txt com o texto do corpo")
    parser.add_argument(
        "--indicador",
        action="append",
        dest="indicadores",
        metavar="CHAVE=VALOR",
        help="Métrica exibida no corpo do e-mail; pode ser repetido",
    )
    parser.add_argument(
        "--agendar",
        metavar="HH:MM",
        help="Agenda o envio diário neste horário (24h) e mantém o processo em execução",
    )
    parser.add_argument(
        "--enviar-ao-iniciar",
        action="store_true",
        help="Com --agendar (ou horario_envio no config.ini): envia uma vez imediatamente, além do agendamento diário",
    )
    parser.add_argument(
        "--agora",
        action="store_true",
        help="Força um envio único imediato, ignorando qualquer agendamento configurado",
    )
    parser.add_argument("--teste", action="store_true", help="Monta os e-mails mas não envia de fato")
    args = parser.parse_args()

    try:
        config = carregar_configuracao(args.config)

        caminho_pdf = args.pdf or config.relatorio_pdf_padrao
        if not caminho_pdf:
            raise ErroDeRelatorio(
                "Nenhum PDF informado. Use --pdf ou preencha 'pdf_padrao' na seção [relatorio] do config.ini."
            )

        destinatarios = (
            [e.strip() for e in args.destinatarios.split(",") if e.strip()]
            if args.destinatarios
            else list(config.relatorio_destinatarios)
        )

        mensagem = _ler_mensagem(args)
        indicadores = _analisar_indicadores(args.indicadores)

        def enviar_uma_vez() -> list:
            """Um ciclo de envio; erros propagam para quem chamou tratar."""
            return enviar_relatorio(
                config, destinatarios, caminho_pdf, args.titulo, mensagem, indicadores or None, args.teste
            )

        def tarefa_agendada() -> None:
            """
            Wrapper usado pelo agendador: nunca propaga exceção.

            O processo do agendador fica rodando por dias; uma falha pontual
            (rede fora do ar num dia específico) não pode derrubá-lo — ele
            deve seguir tentando nos próximos agendamentos.
            """
            try:
                enviar_uma_vez()
            except (ErroDeRelatorio, ErroDeAnexo) as erro:
                logger.error("Relatório diário não enviado: %s", erro)
            except Exception:
                logger.exception("Erro inesperado ao enviar o relatório diário.")

        horario = args.agendar or config.relatorio_horario_envio

        if args.agora or not horario:
            resultados = enviar_uma_vez()
            return 1 if any(resultado.status == "falha" for resultado in resultados) else 0

        validar_horario(horario)
        agendar_diario(horario, tarefa_agendada)
        if args.enviar_ao_iniciar:
            tarefa_agendada()
        executar_agendador()

    except (ErroDeConfiguracao, ErroDeRelatorio, ErroDeAnexo, ErroDeAgendamento, FileNotFoundError) as erro:
        logger.error(str(erro))
        return 1
    except KeyboardInterrupt:
        logger.info("Agendador interrompido pelo usuário.")
        return 0
    except Exception:
        logger.exception("Erro inesperado.")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
