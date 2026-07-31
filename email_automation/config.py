"""Carregamento e validação das configurações da aplicação (config.ini)."""

from configparser import ConfigParser
from dataclasses import dataclass, field
from pathlib import Path


class ErroDeConfiguracao(Exception):
    """Lançada quando o arquivo de configuração está ausente ou inválido."""


@dataclass
class Configuracao:
    """Agrupa todas as configurações da aplicação em um único objeto."""

    # Servidores
    imap_servidor: str
    imap_porta: int
    smtp_servidor: str
    smtp_porta: int

    # Credenciais
    email: str
    senha: str

    # Anexos
    pasta_anexos: Path
    extensoes_permitidas: tuple = field(default_factory=tuple)
    tamanho_maximo_bytes: int = 25 * 1024 * 1024

    # Resposta automática
    mensagem_resposta: str = "Recebido."

    # Execução
    modo_continuo: bool = False
    intervalo_segundos: int = 300

    # Disparo em massa
    nome_remetente: str = ""
    lista_contatos: str = "contatos.csv"
    pasta_relatorios: Path = Path("relatorios")
    intervalo_envio_segundos: float = 2.0
    anexos_padrao: tuple = field(default_factory=tuple)

    # Relatório diário (relatorio.py)
    relatorio_destinatarios: tuple = field(default_factory=tuple)
    relatorio_pdf_padrao: str = ""
    relatorio_horario_envio: str = ""
    relatorio_titulo: str = "Relatório Diário"
    relatorio_mensagem: str = "Segue em anexo o relatório referente ao dia de hoje."


def carregar_configuracao(caminho: str = "config.ini") -> Configuracao:
    """
    Lê o arquivo config.ini e retorna um objeto Configuracao validado.

    Args:
        caminho: Caminho do arquivo de configuração.

    Returns:
        Instância de Configuracao com todos os parâmetros carregados.

    Raises:
        ErroDeConfiguracao: Se o arquivo não existir ou faltarem campos
            obrigatórios (servidores e credenciais).
    """
    arquivo = Path(caminho)
    if not arquivo.exists():
        raise ErroDeConfiguracao(
            f"Arquivo de configuração não encontrado: '{caminho}'. "
            "Copie 'config.example.ini' para 'config.ini' e preencha suas credenciais."
        )

    parser = ConfigParser()
    try:
        # utf-8-sig tolera o BOM que o Bloco de Notas/PowerShell inserem ao salvar
        parser.read(arquivo, encoding="utf-8-sig")
    except Exception as erro:
        raise ErroDeConfiguracao(f"Arquivo de configuração inválido ('{caminho}'): {erro}") from erro

    try:
        email = parser.get("credenciais", "email").strip()
        senha = parser.get("credenciais", "senha").strip()
    except Exception as erro:
        raise ErroDeConfiguracao(f"Seção [credenciais] inválida no config.ini: {erro}") from erro

    if not email or not senha or "seu_email" in email:
        raise ErroDeConfiguracao(
            "Preencha 'email' e 'senha' na seção [credenciais] do config.ini. "
            "Para Gmail/Outlook, utilize uma senha de aplicativo."
        )

    extensoes = tuple(
        ext.strip().lower()
        for ext in parser.get("anexos", "extensoes_permitidas", fallback=".pdf,.docx,.xlsx").split(",")
        if ext.strip()
    )

    anexos_padrao = tuple(
        caminho.strip()
        for caminho in parser.get("disparo", "anexos_padrao", fallback="").split(",")
        if caminho.strip()
    )

    relatorio_destinatarios = tuple(
        destinatario.strip()
        for destinatario in parser.get("relatorio", "destinatarios", fallback="").split(",")
        if destinatario.strip()
    )

    return Configuracao(
        imap_servidor=parser.get("imap", "servidor", fallback="imap.gmail.com"),
        imap_porta=parser.getint("imap", "porta", fallback=993),
        smtp_servidor=parser.get("smtp", "servidor", fallback="smtp.gmail.com"),
        smtp_porta=parser.getint("smtp", "porta", fallback=587),
        email=email,
        senha=senha,
        pasta_anexos=Path(parser.get("anexos", "pasta_destino", fallback="anexos")),
        extensoes_permitidas=extensoes,
        tamanho_maximo_bytes=parser.getint("anexos", "tamanho_maximo_mb", fallback=25) * 1024 * 1024,
        mensagem_resposta=parser.get(
            "resposta",
            "mensagem",
            fallback="Recebido. Seu e-mail foi processado com sucesso.",
        ),
        modo_continuo=parser.getboolean("execucao", "modo_continuo", fallback=False),
        intervalo_segundos=parser.getint("execucao", "intervalo_segundos", fallback=300),
        nome_remetente=parser.get("disparo", "nome_remetente", fallback=""),
        lista_contatos=parser.get("disparo", "lista_contatos", fallback="contatos.csv"),
        pasta_relatorios=Path(parser.get("disparo", "pasta_relatorios", fallback="relatorios")),
        intervalo_envio_segundos=parser.getfloat("disparo", "intervalo_envio_segundos", fallback=2.0),
        anexos_padrao=anexos_padrao,
        relatorio_destinatarios=relatorio_destinatarios,
        relatorio_pdf_padrao=parser.get("relatorio", "pdf_padrao", fallback=""),
        relatorio_horario_envio=parser.get("relatorio", "horario_envio", fallback=""),
        relatorio_titulo=parser.get("relatorio", "titulo", fallback="Relatório Diário"),
        relatorio_mensagem=parser.get(
            "relatorio",
            "mensagem",
            fallback="Segue em anexo o relatório referente ao dia de hoje.",
        ),
    )
