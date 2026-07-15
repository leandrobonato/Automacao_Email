# 📧 Automação de E-mail em Python

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Dependências](https://img.shields.io/badge/depend%C3%AAncias-zero-brightgreen)
![Licença](https://img.shields.io/badge/uso-portf%C3%B3lio-orange)

Sistema de automação que monitora uma caixa de entrada, **lê e-mails não lidos**, **baixa automaticamente os anexos importantes** e **responde ao remetente com confirmação de recebimento** — tudo construído **exclusivamente com a biblioteca padrão do Python** (`imaplib`, `email`, `smtplib`). Zero dependências externas, zero `pip install`.

---

## 💼 O problema que resolve

Empresas que recebem documentos por e-mail (notas fiscais, relatórios, currículos, comprovantes) gastam horas por semana com um trabalho repetitivo: abrir cada mensagem, salvar os anexos na pasta certa e confirmar o recebimento ao remetente.

Esta aplicação elimina esse trabalho manual:

| Antes (manual) | Depois (automatizado) |
|---|---|
| Abrir cada e-mail um a um | Leitura automática dos não lidos |
| Salvar anexos manualmente | Download filtrado por tipo e tamanho |
| Responder "recebido" a cada remetente | Confirmação automática e imediata |
| Risco de esquecer mensagens | Log completo de tudo que foi processado |

## ⚙️ Como funciona

```mermaid
flowchart LR
    A[📥 Caixa de entrada] -->|IMAP / SSL| B[Busca e-mails<br>não lidos]
    B --> C[Baixa anexos<br>importantes]
    C --> D[💾 Pasta local<br>organizada]
    B --> E[Responde<br>“Recebido”]
    E -->|SMTP / STARTTLS| F[📤 Remetente]
    B --> G[Marca como lido<br>após sucesso]
```

1. **Leitura (IMAP):** conecta com criptografia SSL e busca mensagens com a flag `UNSEEN`, sem marcá-las como lidas prematuramente (`BODY.PEEK`).
2. **Anexos:** percorre cada mensagem e salva apenas os anexos com extensões configuradas (ex.: `.pdf`, `.xlsx`), respeitando limite de tamanho, com nomes sanitizados e sem sobrescrever arquivos.
3. **Resposta (SMTP):** envia "Recebido" ao remetente, encadeada na mesma conversa (`In-Reply-To`), listando os anexos armazenados.
4. **Confiabilidade:** a mensagem só é marcada como lida **após** o processamento completo — se algo falhar, ela permanece não lida e é reprocessada no próximo ciclo.

## ✨ Destaques técnicos

- 🐍 **100% biblioteca padrão** — roda em qualquer máquina com Python 3.10+, sem instalar nada
- 🔒 **Segurança:** conexões criptografadas (SSL/STARTTLS), credenciais fora do código e do versionamento, sanitização de nomes de arquivo contra *path traversal*
- 🔁 **Proteção contra loops de resposta:** ignora remetentes `no-reply`, mensagens automáticas (`Auto-Submitted`) e e-mails da própria conta
- 🌐 **Suporte a acentuação:** decodifica corretamente assuntos, remetentes e nomes de anexos em qualquer charset (RFC 2047)
- 📋 **Log completo** em arquivo e console, com data e nível de cada evento
- 🧩 **Arquitetura modular:** cada responsabilidade em seu módulo, fácil de estender e testar

## 🚀 Como executar

**Pré-requisito:** Python 3.10 ou superior. Nada mais.

```bash
# 1. Clone o repositório
git clone https://github.com/seu-usuario/Automacao_Email.git
cd Automacao_Email

# 2. Crie sua configuração a partir do exemplo
copy config.example.ini config.ini    # Windows
# cp config.example.ini config.ini    # Linux/macOS

# 3. Edite o config.ini com seu e-mail e senha de aplicativo

# 4. Execute
python main.py              # ciclo único
python main.py --continuo   # monitoramento contínuo
```

> **💡 Gmail/Outlook:** por segurança, essas plataformas exigem uma **senha de aplicativo** (não a senha normal da conta). No Gmail, gere a sua em [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).

## 📁 Estrutura do projeto

```
Automacao_Email/
├── main.py                      # Ponto de entrada e orquestração
├── config.example.ini           # Modelo de configuração
├── email_automation/
│   ├── config.py                # Carregamento e validação do config.ini
│   ├── imap_client.py           # Conexão IMAP e busca de não lidos
│   ├── attachments.py           # Filtro e download de anexos
│   ├── responder.py             # Resposta automática via SMTP
│   └── logger.py                # Logging em arquivo + console
├── docs/
│   └── DOCUMENTACAO.md          # Documentação técnica completa
├── anexos/                      # Criada em runtime (anexos baixados)
└── logs/                        # Criada em runtime (histórico de execução)
```

## 🛠️ Tecnologias

| Biblioteca | Papel |
|---|---|
| `imaplib` | Leitura da caixa de entrada via protocolo IMAP com SSL |
| `email` | Parsing de mensagens MIME, cabeçalhos e anexos |
| `smtplib` | Envio das confirmações via SMTP com STARTTLS |
| `configparser`, `logging`, `pathlib` | Configuração, auditoria e manipulação segura de arquivos |

## 📈 Possíveis extensões

- Classificação de e-mails por regras ou IA
- Encaminhamento automático para setores específicos
- Integração com ERP/CRM para dar entrada em documentos
- Painel web com histórico de processamento

## 📚 Documentação

A documentação técnica completa — arquitetura, referência de módulos, fluxo de dados, tratamento de erros e guia de solução de problemas — está em [docs/DOCUMENTACAO.md](docs/DOCUMENTACAO.md).

---

**Desenvolvido por Leandro Miozzo Bonato** · Projeto de portfólio demonstrando automação de processos com Python puro.
