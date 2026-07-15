"""
Automação de E-mail — ponto de entrada da aplicação.

Fluxo executado a cada ciclo:
    1. Conecta ao servidor IMAP e busca e-mails não lidos;
    2. Baixa os anexos importantes (extensões configuráveis);
    3. Responde ao remetente com confirmação de recebimento via SMTP;
    4. Marca a mensagem como lida somente após o processamento completo.

Uso:
    python main.py                     # executa um ciclo único
    python main.py --continuo          # executa em loop (intervalo do config.ini)
    python main.py --config outro.ini  # usa outro arquivo de configuração
"""

import argparse
import sys
import time

from email_automation.attachments import baixar_anexos_importantes
from email_automation.config import Configuracao, ErroDeConfiguracao, carregar_configuracao
from email_automation.imap_client import ClienteIMAP, decodificar_cabecalho
from email_automation.logger import configurar_logger
from email_automation.responder import enviar_confirmacao

logger = configurar_logger()


def processar_caixa_de_entrada(config: Configuracao) -> int:
    """
    Executa um ciclo completo de processamento da caixa de entrada.

    Returns:
        Quantidade de e-mails processados com sucesso.
    """
    processados = 0

    with ClienteIMAP(config.imap_servidor, config.imap_porta, config.email, config.senha) as cliente:
        for uid, mensagem in cliente.buscar_nao_lidos():
            remetente = decodificar_cabecalho(str(mensagem.get("From", "desconhecido")))
            assunto = decodificar_cabecalho(str(mensagem.get("Subject", "(sem assunto)")))
            logger.info("Processando e-mail de %s — assunto: %s", remetente, assunto)

            try:
                anexos = baixar_anexos_importantes(
                    mensagem,
                    config.pasta_anexos,
                    config.extensoes_permitidas,
                    config.tamanho_maximo_bytes,
                )

                enviar_confirmacao(
                    config.smtp_servidor,
                    config.smtp_porta,
                    config.email,
                    config.senha,
                    mensagem,
                    config.mensagem_resposta,
                    anexos,
                )

                # Só marca como lido depois de baixar anexos e responder:
                # se algo falhar, o e-mail permanece não lido para reprocessamento
                cliente.marcar_como_lido(uid)
                processados += 1

            except Exception:
                logger.exception(
                    "Erro ao processar e-mail de %s; a mensagem permanecerá como não lida.",
                    remetente,
                )

    return processados


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Automação de e-mail: lê não lidos, baixa anexos e confirma recebimento."
    )
    parser.add_argument(
        "--config",
        default="config.ini",
        help="Caminho do arquivo de configuração (padrão: config.ini)",
    )
    parser.add_argument(
        "--continuo",
        action="store_true",
        help="Executa em loop contínuo, verificando a caixa de entrada periodicamente",
    )
    args = parser.parse_args()

    try:
        config = carregar_configuracao(args.config)
    except ErroDeConfiguracao as erro:
        logger.error(str(erro))
        return 1

    executar_em_loop = args.continuo or config.modo_continuo

    logger.info("=== Automação de E-mail iniciada (conta: %s) ===", config.email)

    try:
        while True:
            total = processar_caixa_de_entrada(config)
            logger.info("Ciclo concluído: %d e-mail(s) processado(s).", total)

            if not executar_em_loop:
                break

            logger.info("Próxima verificação em %d segundos...", config.intervalo_segundos)
            time.sleep(config.intervalo_segundos)

    except KeyboardInterrupt:
        logger.info("Execução interrompida pelo usuário.")
    except Exception:
        logger.exception("Erro inesperado durante a execução.")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
