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
    parser.read(arquivo, encoding="utf-8")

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
    )
