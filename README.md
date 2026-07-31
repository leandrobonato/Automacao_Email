# 📧 Automação de E-mail em Python

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.0%2B-150458?logo=pandas&logoColor=white)
![openpyxl](https://img.shields.io/badge/openpyxl-3.1%2B-217346)
![schedule](https://img.shields.io/badge/schedule-1.2%2B-lightgrey)
![Licença](https://img.shields.io/badge/uso-portf%C3%B3lio-orange)

Sistema completo de automação de e-mail corporativo, cobrindo três frentes:

- 📥 **Recebimento** — lê e-mails não lidos, **baixa os anexos importantes** e **responde com confirmação de recebimento**
- 📤 **Disparo em massa** — lê **nome e dados diretamente de uma planilha Excel** (via `openpyxl`), **personaliza centenas de e-mails** com **templates HTML** e anexos automáticos
- 📊 **Relatório diário** — envia um e-mail **formatado em HTML direto no Python**, com **anexo em PDF**, **agendado para o horário que você definir**

Construído sobre `imaplib`, `email`/`email.mime`, `smtplib`, `pandas`, `openpyxl` e `schedule`.

---

## 💼 O problema que resolve

Equipes que trabalham com e-mail perdem horas por semana em rotinas repetitivas: **processar** o que chega, **enviar** comunicações individualizadas para dezenas de contatos e **preparar e disparar relatórios** todo santo dia, no mesmo horário.

| Antes (manual) | Depois (automatizado) |
|---|---|
| Abrir cada e-mail e salvar anexos à mão | Download automático, filtrado por tipo e tamanho |
| Responder "recebido" um a um | Confirmação automática e imediata |
| Copiar, colar e trocar o nome em cada e-mail | Personalização por contato a partir da planilha |
| Anexar o mesmo PDF 200 vezes | Anexos aplicados automaticamente a toda a campanha |
| Lembrar de exportar e enviar o relatório às 8h todo dia | Envio agendado, automático, todos os dias no mesmo horário |
| Não saber quem recebeu o quê | Relatório CSV com o status de cada envio |

## ⚙️ Como funciona

```mermaid
flowchart TB
    subgraph R["📥 Recebimento — main.py"]
        A[Caixa de entrada] -->|IMAP / SSL| B[Busca não lidos]
        B --> C[Baixa anexos importantes]
        C --> D[Pasta local organizada]
        B --> E[Responde “Recebido”]
        E -->|SMTP| F[Remetente]
    end
    subgraph D2["📤 Disparo — disparador.py"]
        G[Planilha Excel<br>nome + dados] -->|openpyxl| H[Limpeza e validação]
        H --> I[Personaliza assunto e corpo<br>por contato]
        J[Template HTML] --> I
        K[Anexos] --> L[Envia via SMTP]
        I --> L
        L --> M[Relatório CSV<br>enviados x falhas]
    end
    subgraph D3["📊 Relatório diário — relatorio.py"]
        N[Horário definido<br>pelo usuário] -->|schedule| O[Dispara todo dia<br>no horário certo]
        O --> P[Monta HTML<br>direto em Python]
        Q[PDF do relatório] --> R[Envia por SMTP]
        P --> R
    end
```

## ✨ Destaques técnicos

- 🎯 **Personalização real:** qualquer coluna da planilha vira variável no texto (`{primeiro_nome}`, `{empresa}`, `{cidade}`), tanto no assunto quanto no template HTML
- 📊 **Excel lido direto com openpyxl:** sem passar pelo parser de Excel do pandas — datas saem formatadas (`15/07/2026`, não `2026-07-15 00:00:00`) e códigos com zero à esquerda (CEP, matrícula) não viram número quebrado
- 🧹 **Lista à prova de bagunça:** remove duplicatas, linhas vazias e e-mails inválidos automaticamente — registrando no log o que foi descartado
- 🎨 **Templates HTML de verdade:** o corpo do e-mail é um `.html` com estilo próprio (cores, botão, layout em tabela), não um texto simples
- 🛡️ **Falha rápida antes do disparo:** um modelo com variável inexistente derruba a campanha com **zero** e-mails enviados, nunca na metade
- 🔁 **Falhas isoladas:** um endereço recusado não interrompe a campanha; ele entra no relatório para reenvio
- ⚡ **Escala:** planilhas lidas em modo `read_only` do openpyxl (baixo uso de memória) e anexos lidos do disco **uma vez** — testado com centenas de contatos em menos de 1 segundo de preparo
- 🧪 **Modo teste (`--teste`):** simula o envio inteiro e gera o relatório sem enviar nada
- 🎨 **HTML nativo:** o corpo do relatório diário é montado inteiramente em Python (tabelas, cores, indicadores), sem depender de nenhum template externo
- ⏰ **Agendamento configurável:** o horário de envio do relatório é definido pelo usuário (`--agendar HH:MM` ou no `config.ini`) e mantido pela biblioteca `schedule`
- 🔒 **Segurança:** SSL/STARTTLS, credenciais fora do código e do Git, sanitização de anexos contra *path traversal*
- 🚦 **Anti-loop e anti-spam:** ignora remetentes `no-reply`/automáticos e aplica intervalo configurável entre envios
- 🌐 **Acentuação correta** em assuntos, nomes e anexos (RFC 2047 / UTF-8)

## 🚀 Como executar

**Pré-requisito:** Python 3.10+.

```bash
git clone https://github.com/seu-usuario/Automacao_Email.git
cd Automacao_Email

# O recebimento roda sem dependências; disparo e relatório usam pandas/openpyxl/schedule:
pip install -r requirements.txt

copy config.example.ini config.ini    # Windows  (Linux/macOS: cp)
# edite o config.ini com seu e-mail e senha de aplicativo
```

### 📥 Recebimento — anexos e confirmação

```bash
python main.py              # processa a caixa de entrada uma vez
python main.py --continuo   # monitora continuamente
```

### 📤 Disparo em massa — planilha Excel + template HTML

```bash
copy contatos.example.xlsx contatos.xlsx   # e preencha com seus contatos (centenas de linhas, à vontade)

# 1. Sempre simule primeiro:
python disparador.py --contatos contatos.xlsx \
                     --assunto "Proposta para {empresa}" \
                     --corpo modelos/exemplo.txt \
                     --html modelos/proposta.html \
                     --teste

# 2. Dispare de verdade, com anexo para todos:
python disparador.py --contatos contatos.xlsx \
                     --assunto "Proposta para {empresa}" \
                     --corpo modelos/exemplo.txt \
                     --html modelos/proposta.html \
                     --anexos docs/catalogo.pdf
```

**Lista de contatos** (`contatos.xlsx`, lida diretamente com `openpyxl`) — `nome` e `email` são obrigatórios; **qualquer outra coluna vira variável**:

| nome | email | empresa | cidade |
|---|---|---|---|
| Maria Silva | maria@empresa.com | Empresa Exemplo | Porto Alegre |

**Template HTML** (`modelos/proposta.html`, trecho):

```html
<p>Olá, {primeiro_nome}!</p>
<p>Espero que esteja tudo bem na {empresa}, aí em {cidade}.</p>
```

**Resultado enviado para a Maria:** um e-mail com o layout completo do template (cabeçalho colorido, botão de ação, rodapé) e o texto *"Olá, Maria! Espero que esteja tudo bem na Empresa Exemplo, aí em Porto Alegre."* — com o catálogo anexado e uma linha no relatório confirmando a entrega. O `--corpo` (texto puro) continua obrigatório como *fallback* para clientes de e-mail que não exibem HTML.

### 📊 Relatório diário — HTML + PDF, no horário que você definir

```bash
# Envia uma vez, agora, para validar o resultado:
python relatorio.py --pdf relatorios/fechamento.pdf --destinatarios diretoria@empresa.com --agora

# Agenda o envio diário às 08:00 — o processo fica rodando, disparando todo dia nesse horário
python relatorio.py --pdf relatorios/fechamento.pdf --agendar 08:00

# Com métricas exibidas em uma tabela dentro do e-mail
python relatorio.py --pdf vendas.pdf --agendar 08:00 \
    --indicador "Pedidos=128" --indicador "Faturamento=R$ 42.500"
```

Não é preciso escrever HTML: o corpo (título, parágrafos, tabela de indicadores e nota do anexo) é **montado pelo próprio Python**, com um layout já pronto para os principais clientes de e-mail. O horário de disparo pode vir do `config.ini` (`horario_envio`) ou da linha de comando (`--agendar HH:MM`); o processo usa a biblioteca `schedule` para acordar todos os dias nesse horário e enviar sozinho.

> **💡 Gmail/Outlook:** exigem **senha de aplicativo** (não a senha da conta). No Gmail: [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).

## 📁 Estrutura do projeto

```
Automacao_Email/
├── main.py                      # Entrada: recebimento (anexos + confirmação)
├── disparador.py                # Entrada: campanha de disparo em massa
├── relatorio.py                 # Entrada: relatório diário agendado (HTML + PDF)
├── config.example.ini           # Modelo de configuração
├── contatos.example.csv         # Modelo de lista de contatos (CSV)
├── contatos.example.xlsx        # Modelo de lista de contatos (Excel, lido com openpyxl)
├── requirements.txt             # pandas + openpyxl + schedule
├── email_automation/
│   ├── config.py                # Configuração central (config.ini)
│   ├── logger.py                # Logging em arquivo + console
│   ├── imap_client.py           # [Recebimento] IMAP e busca de não lidos
│   ├── attachments.py           # [Recebimento] Filtro e download de anexos
│   ├── responder.py             # [Recebimento] Resposta "Recebido"
│   ├── contacts.py              # [Disparo] CSV via pandas · Excel via openpyxl direto
│   ├── template.py              # [Disparo] Personalização do texto/HTML
│   ├── dispatcher.py            # [Disparo/Relatório] Montagem MIME e envio SMTP
│   ├── campaign.py              # [Disparo] Orquestração e relatório
│   ├── report.py                # [Relatório] HTML em Python + envio do PDF
│   └── scheduler.py             # [Relatório] Agendamento diário (schedule)
├── modelos/                     # Modelo de corpo (.txt) e template HTML (proposta.html)
├── docs/DOCUMENTACAO.md         # Documentação técnica completa
├── anexos/ · logs/ · relatorios/  # Criadas em runtime
```

## 🛠️ Tecnologias

| Biblioteca | Papel |
|---|---|
| `imaplib` | Leitura da caixa de entrada via IMAP com SSL |
| `email` / `email.mime` | Parsing das mensagens recebidas e montagem das mensagens enviadas (texto + HTML + anexos) |
| `smtplib` | Envio das confirmações, campanhas e relatórios via SMTP/STARTTLS |
| `pandas` | Limpeza, validação e deduplicação da lista de contatos; geração dos relatórios de entrega (CSV) |
| `openpyxl` | Leitura direta de planilhas Excel (`.xlsx`), célula a célula, preservando datas e números formatados |
| `schedule` | Agendamento do envio diário no horário definido pelo usuário |
| `configparser`, `logging`, `pathlib` | Configuração, auditoria e manipulação segura de arquivos |

## 📈 Possíveis extensões

- Geração automática do PDF do relatório (hoje ele é fornecido pronto)
- Descadastro automático (link de opt-out) e supressão de contatos
- Integração com CRM/BI para alimentar a lista de contatos e os indicadores
- Painel web com histórico de campanhas, relatórios e taxa de entrega

## 📚 Documentação

Documentação técnica completa — arquitetura, referência de módulos, fluxos, configuração, tratamento de erros e solução de problemas — em [docs/DOCUMENTACAO.md](docs/DOCUMENTACAO.md).

---

**Desenvolvido por Leandro Miozzo Bonato** · Projeto de portfólio demonstrando automação de processos de e-mail com Python.
