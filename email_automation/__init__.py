"""
Automação de E-mail — pacote principal.

Três subsistemas que compartilham configuração e log:

- Recebimento: lê e-mails não lidos via IMAP, baixa anexos importantes
  e responde com confirmação de recebimento via SMTP.
- Disparo em massa: lê nome e dados de uma planilha (openpyxl para Excel,
  pandas para CSV), personaliza centenas de e-mails com templates HTML
  e anexos, via SMTP/email.mime.
- Relatório diário: formata o e-mail em HTML direto em Python, anexa
  um PDF e envia no horário definido pelo usuário (schedule).
"""

__version__ = "4.0.0"
__author__ = "Leandro Miozzo Bonato"
