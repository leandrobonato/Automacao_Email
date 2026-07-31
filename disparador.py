"""
Disparador de E-mails — ponto de entrada da campanha em massa.

Lê uma lista de contatos (CSV/Excel), personaliza assunto e corpo com os
dados de cada contato, anexa os arquivos configurados e envia via SMTP,
gerando um relatório CSV ao final.

Uso:
    # Simula a campanha sem enviar nada (recomendado antes do disparo real)
    python disparador.py --assunto "Proposta para {empresa}" --corpo modelos/proposta.txt --teste

    # Dispara de verdade, com anexo para todos os contatos
    python disparador.py --contatos contatos.csv \
        --assunto "Proposta para {empresa}" \
        --corpo modelos/proposta.txt \
        --anexos docs/catalogo.pdf

    # Envia só para os 3 primeiros contatos (validação real em pequena escala)
    python disparador.py --corpo modelos/proposta.txt --assunto "Olá" --limite 3
"""

import argparse
import sys
from pathlib import Path

from email_automation.campaign import executar_campanha
from email_automation.config import ErroDeConfiguracao, carregar_configuracao
from email_automation.contacts import ErroDeContatos
from email_automation.dispatcher import ErroDeAnexo
from email_automation.logger import configurar_logger
from email_automation.template import ErroDeTemplate

logger = configurar_logger()


def _ler_modelo(caminho: str) -> str:
    """Lê o arquivo de modelo do corpo do e-mail."""
    arquivo = Path(caminho)
    if not arquivo.is_file():
        raise FileNotFoundError(f"Modelo não encontrado: '{caminho}'.")
    return arquivo.read_text(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Disparador de e-mails personalizados com anexos.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Variáveis de personalização: qualquer coluna da lista de contatos,\n"
            "entre chaves. Ex.: {nome}, {primeiro_nome}, {email}, {empresa}."
        ),
    )
    parser.add_argument("--config", default="config.ini", help="Arquivo de configuração (padrão: config.ini)")
    parser.add_argument("--contatos", help="Lista de contatos .csv/.xlsx (padrão: o definido no config.ini)")
    parser.add_argument("--assunto", required=True, help="Assunto do e-mail (aceita variáveis)")
    parser.add_argument("--corpo", required=True, help="Arquivo .txt com o modelo do corpo (aceita variáveis)")
    parser.add_argument("--html", help="Arquivo .html opcional com a versão HTML do corpo")
    parser.add_argument("--anexos", nargs="*", default=None, help="Arquivos a anexar em todos os e-mails")
    parser.add_argument("--limite", type=int, help="Envia apenas para os N primeiros contatos")
    parser.add_argument(
        "--teste",
        action="store_true",
        help="Simula a campanha (monta as mensagens e gera o relatório, sem enviar)",
    )
    args = parser.parse_args()

    try:
        config = carregar_configuracao(args.config)

        corpo = _ler_modelo(args.corpo)
        corpo_html = _ler_modelo(args.html) if args.html else None

        # Precedência: argumento da linha de comando > valor do config.ini
        contatos = args.contatos or config.lista_contatos
        anexos = args.anexos if args.anexos is not None else list(config.anexos_padrao)

        resultados = executar_campanha(
            config=config,
            caminho_contatos=contatos,
            assunto=args.assunto,
            corpo=corpo,
            corpo_html=corpo_html,
            anexos=anexos,
            modo_teste=args.teste,
            limite=args.limite,
        )

    except (ErroDeConfiguracao, ErroDeContatos, ErroDeTemplate, ErroDeAnexo, FileNotFoundError) as erro:
        # Erros de uso: mensagem clara, sem stack trace
        logger.error(str(erro))
        return 1
    except KeyboardInterrupt:
        logger.info("Campanha interrompida pelo usuário.")
        return 1
    except Exception:
        logger.exception("Erro inesperado durante a campanha.")
        return 1

    # Código de saída != 0 quando houve falhas, para uso em agendadores/CI
    return 1 if any(resultado.status == "falha" for resultado in resultados) else 0


if __name__ == "__main__":
    sys.exit(main())
