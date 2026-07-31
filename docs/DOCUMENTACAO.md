# Documentação Técnica — Automação de E-mail

> Versão 4.0.0 · Python 3.10+ · Dependências: pandas, openpyxl, schedule

Este documento descreve a arquitetura, os módulos, os fluxos e as decisões técnicas da aplicação. Para visão geral e uso rápido, consulte o [README](../README.md).

O sistema tem **três subsistemas independentes** que compartilham configuração e log:

| Subsistema | Entrada | O que faz |
|---|---|---|
| 📥 **Recebimento** | `main.py` | Lê não lidos, baixa anexos, responde "Recebido" |
| 📤 **Disparo em massa** | `disparador.py` | Lê nome e dados de uma planilha (openpyxl/pandas), personaliza centenas de e-mails com templates HTML e anexos |
| 📊 **Relatório diário** | `relatorio.py` | Monta HTML em Python, anexa PDF, envia no horário agendado |

---

## Índice

1. [Arquitetura](#1-arquitetura)
2. [Subsistema de recebimento](#2-subsistema-de-recebimento)
3. [Subsistema de disparo](#3-subsistema-de-disparo)
4. [Subsistema de relatório diário](#4-subsistema-de-relatório-diário)
5. [Referência dos módulos](#5-referência-dos-módulos)
6. [Configuração (config.ini)](#6-configuração-configini)
7. [Lista de contatos](#7-lista-de-contatos)
8. [Personalização do texto](#8-personalização-do-texto)
9. [Anexos](#9-anexos)
10. [Formatação HTML do relatório](#10-formatação-html-do-relatório)
11. [Agendamento](#11-agendamento)
12. [Relatórios de entrega (CSV)](#12-relatórios-de-entrega-csv)
13. [Tratamento de erros e confiabilidade](#13-tratamento-de-erros-e-confiabilidade)
14. [Segurança](#14-segurança)
15. [Logs](#15-logs)
16. [Solução de problemas](#16-solução-de-problemas)
17. [Como estender](#17-como-estender)

---

## 1. Arquitetura

Cada módulo tem uma responsabilidade única; os pontos de entrada apenas orquestram.

```
   ┌──────────┐      ┌──────────────┐      ┌──────────────┐
   │ main.py  │      │disparador.py │      │ relatorio.py │
   │(recebim.)│      │  (disparo)   │      │  (relatório) │
   └────┬─────┘      └──────┬───────┘      └──────┬───────┘
        │                   │                      │
 ┌──────┼───────┐    ┌──────▼───────┐       ┌──────▼───────┐
 │      │       │    │ campaign.py  │       │  report.py   │
┌▼───┐ ┌▼─────┐┌▼───┐│(orquestração)│       │ (HTML + PDF) │
│imap│ │attach││resp│└──┬─────┬─────┘       └──────┬───────┘
│_cli│ │ments ││ond.│   │     │                     │
│ent │ │ .py  ││.py │┌──▼─┐ ┌─▼──────┐        ┌─────▼──────┐
└┬───┘ └┬─────┘└┬───┘│cont│ │templa- │        │ scheduler  │
[imap-  [email] [smtp│acts│ │te.py   │        │   .py      │
 lib]           lib] │.py │ └────────┘        │ [schedule] │
                      │    │                   └────────────┘
              [pandas p/ CSV
               openpyxl p/ .xlsx]
                            └────────┬─────────┘
                                     │
                              ┌──────▼───────┐
                              │ dispatcher.py│  ← reusado por
                              │[email.mime + │     disparo E
                              │  smtplib]    │     relatório
                              └──────────────┘

              ┌──────────────────────────────────┐
              │  config.py  ·  logger.py          │  ← compartilhados
              └──────────────────────────────────┘
```

**Reuso deliberado:** `report.py` (relatório diário) não reimplementa envio de e-mail — ele usa a mesma classe `Disparador` e a mesma `salvar_relatorio()` do subsistema de disparo, só muda o que é montado (HTML nativo + um PDF) e como o envio é disparado (agendado, via `scheduler.py`, em vez de uma lista de contatos).

## 2. Subsistema de recebimento

Executado por `python main.py` (`--continuo` para loop). Cada ciclo:

| # | Etapa | Módulo | Detalhe |
|---|-------|--------|---------|
| 1 | Carregar configuração | `config.py` | Valida credenciais |
| 2 | Conectar ao IMAP | `imap_client.py` | `IMAP4_SSL` + `LOGIN` + `SELECT INBOX` |
| 3 | Buscar não lidos | `imap_client.py` | `UID SEARCH UNSEEN` |
| 4 | Baixar mensagem | `imap_client.py` | `UID FETCH (BODY.PEEK[])` — **não** marca como lida |
| 5 | Extrair anexos | `attachments.py` | Filtro por extensão e tamanho; nome sanitizado |
| 6 | Responder "Recebido" | `responder.py` | SMTP + STARTTLS, encadeado na conversa |
| 7 | Marcar como lida | `imap_client.py` | `UID STORE +FLAGS (\Seen)` — só após sucesso |

**Ponto-chave:** o passo 7 só ocorre se 5 e 6 concluírem sem exceção. Falha em qualquer ponto mantém o e-mail *não lido* → reprocessado no próximo ciclo (*at-least-once*).

## 3. Subsistema de disparo

Executado por `python disparador.py`. Lê **nome e dados diretamente de uma planilha** (Excel via `openpyxl`, ou CSV via `pandas`), personaliza um **template HTML** por contato e envia via `smtplib` — pensado para centenas de destinatários em uma única execução. Fluxo de uma campanha:

| # | Etapa | Módulo | Detalhe |
|---|-------|--------|---------|
| 1 | Carregar lista de contatos | `contacts.py` | `.xlsx`/`.xlsm` → **openpyxl direto**; `.csv` → pandas. Limpeza igual para os dois |
| 2 | **Validar o modelo** | `template.py` | Confere as variáveis contra as colunas — **antes** de qualquer envio |
| 3 | Aplicar limite (opcional) | `campaign.py` | `--limite N` para validação em pequena escala |
| 4 | Carregar anexos | `dispatcher.py` | Lidos do disco **uma única vez** |
| 5 | Abrir conexão SMTP | `dispatcher.py` | Uma conexão para toda a campanha |
| 6 | Para cada contato | `campaign.py` | Personaliza assunto/corpo/HTML → monta MIME → envia → pausa |
| 7 | Gravar relatório | `campaign.py` | CSV com status por contato |

**Ponto-chave (falha rápida):** a validação do modelo no passo 2 é o que impede o pior cenário de uma campanha — descobrir no contato nº 150 que `{faturamento}` não existe na planilha, com 149 e-mails já entregues.

**Por que openpyxl em vez do `pd.read_excel` do pandas?** Ao ler uma planilha, o pandas converte datas em objetos `Timestamp` (que apareceriam cruas no e-mail, ex.: `2026-07-15 00:00:00`) e números como CEP ou matrícula em `float` (perdendo o zero à esquerda: `01310-100` vira `1310.0`). Lendo célula a célula com `openpyxl.load_workbook(..., data_only=True, read_only=True)`, cada valor já sai formatado como o operador espera ver no e-mail — ver [§7](#7-lista-de-contatos). O modo `read_only` mantém o consumo de memória baixo mesmo com centenas de linhas, pois itera a planilha em vez de carregá-la inteira.

## 4. Subsistema de relatório diário

Executado por `python relatorio.py`. Formata o corpo em HTML **inteiramente em código Python** (sem arquivo de template) e envia um PDF em anexo, uma vez ou agendado diariamente.

| # | Etapa | Módulo | Detalhe |
|---|-------|--------|---------|
| 1 | Resolver parâmetros | `relatorio.py` | CLI > `config.ini` > padrão do código |
| 2 | Validar PDF e destinatários | `report.py` | `ErroDeRelatorio` se faltar algum |
| 3 | Carregar o PDF | `dispatcher.py` | Lido do disco uma vez, reutilizado para todos os destinatários |
| 4 | **Montar o HTML** | `report.py` | `montar_corpo_html()` gera o documento por f-strings, sem template externo |
| 5a | Envio único (`--agora` ou sem agendamento) | `report.py` | Envia imediatamente e encerra |
| 5b | Envio agendado (`--agendar HH:MM`) | `scheduler.py` | `schedule.every().day.at(horario).do(...)`, loop até `Ctrl+C` |
| 6 | Gravar relatório de entrega | `campaign.py` | CSV com prefixo `relatorio_diario_` |

**Dois modos de operação:**

```bash
# Envio único (roda e termina) — bom para agendar via cron/Agendador do Windows externo
python relatorio.py --pdf fechamento.pdf --destinatarios diretoria@empresa.com --agora

# Agendamento interno (o próprio processo fica de pé, aguardando o horário)
python relatorio.py --pdf fechamento.pdf --agendar 08:00
```

**Robustez do agendador:** a tarefa executada pelo `schedule` (`tarefa_agendada()` em `relatorio.py`) nunca deixa uma exceção escapar. Um erro de rede num dia específico é registrado no log e o processo continua de pé, pronto para tentar de novo no próximo agendamento — ele pode ficar rodando por semanas sem supervisão.

## 5. Referência dos módulos

### 5.1 `main.py` — entrada do recebimento

| Argumento | Padrão | Descrição |
|---|---|---|
| `--config CAMINHO` | `config.ini` | Arquivo de configuração alternativo |
| `--continuo` | desligado | Loop contínuo no intervalo configurado |

- `processar_caixa_de_entrada(config) -> int` — um ciclo completo; erros em um e-mail não interrompem os demais.
- `main() -> int` — código de saída do processo (0 = sucesso, 1 = erro fatal).

### 5.2 `disparador.py` — entrada do disparo

| Argumento | Obrigatório | Descrição |
|---|---|---|
| `--assunto TEXTO` | ✅ | Assunto (aceita variáveis, ex.: `"Proposta — {empresa}"`) |
| `--corpo ARQUIVO` | ✅ | Modelo `.txt` do corpo (aceita variáveis) |
| `--contatos ARQUIVO` | — | Lista `.xlsx`/`.xlsm` (openpyxl) ou `.csv` (pandas); padrão: `lista_contatos` do config |
| `--html ARQUIVO` | — | Template HTML do corpo (ex.: `modelos/proposta.html`) |
| `--anexos A B C` | — | Anexos para todos os contatos (padrão: `anexos_padrao` do config) |
| `--limite N` | — | Envia só para os N primeiros contatos |
| `--teste` | — | Simula tudo, sem enviar |
| `--config CAMINHO` | — | Arquivo de configuração alternativo |

Código de saída: `0` se todos os envios deram certo; `1` se houve qualquer falha ou erro de uso.

### 5.3 `relatorio.py` — entrada do relatório diário

| Argumento | Descrição |
|---|---|
| `--pdf ARQUIVO` | PDF a anexar (padrão: `relatorio.pdf_padrao` do config) |
| `--destinatarios A,B` | E-mails separados por vírgula (padrão: `relatorio.destinatarios` do config) |
| `--titulo TEXTO` | Título do e-mail (padrão: `relatorio.titulo` do config) |
| `--mensagem TEXTO` | Corpo (parágrafos separados por linha em branco) |
| `--mensagem-arquivo ARQUIVO` | Corpo lido de um `.txt`, alternativa a `--mensagem` |
| `--indicador CHAVE=VALOR` | Métrica exibida em tabela no e-mail; repetível |
| `--agendar HH:MM` | Agenda o envio diário nesse horário e mantém o processo rodando |
| `--enviar-ao-iniciar` | Com `--agendar`: também envia uma vez imediatamente, ao iniciar |
| `--agora` | Força envio único, ignorando qualquer agendamento configurado |
| `--teste` | Monta as mensagens mas não envia |
| `--config CAMINHO` | Arquivo de configuração alternativo |

**Resolução do modo de execução** (em `main()`):

```
se --agora OU não houver horário definido (nem --agendar, nem config.ini):
    envia uma vez e encerra (código de saída reflete sucesso/falha)
senão:
    valida o horário, agenda com schedule.every().day.at(horario)
    se --enviar-ao-iniciar: também envia uma vez, imediatamente
    entra em loop (schedule.run_pending()) até Ctrl+C
```

### 5.4 `email_automation/config.py`

Converte o `config.ini` no dataclass `Configuracao`, com padrões e validação.

- `carregar_configuracao(caminho) -> Configuracao` — lê com `utf-8-sig` (tolera o BOM que o Bloco de Notas insere) e lança `ErroDeConfiguracao` com mensagem orientativa se o arquivo faltar, estiver malformado ou as credenciais não estiverem preenchidas.
- `ErroDeConfiguracao` — tratada nos pontos de entrada sem stack trace (é erro de usuário, não de programa).

### 5.5 `email_automation/imap_client.py`

- `ClienteIMAP(servidor, porta, usuario, senha)` — *context manager* que garante `logout`.
  - `buscar_nao_lidos() -> list[tuple[bytes, Message]]` — usa `BODY.PEEK[]`, que **não** altera a flag de não lido.
  - `marcar_como_lido(uid)` — aplica `\Seen`.
- `decodificar_cabecalho(valor) -> str` — decodifica cabeçalhos RFC 2047 (assuntos acentuados em Base64/quoted-printable), tolerante a charsets inválidos. Reutilizado também para ler cabeçalhos das mensagens enviadas pelo disparo/relatório.

**Por que UID e não número de sequência?** Números de sequência mudam quando mensagens são apagadas durante a sessão; UIDs são estáveis, eliminando o risco de marcar a mensagem errada como lida.

### 5.6 `email_automation/attachments.py`

- `baixar_anexos_importantes(mensagem, pasta, extensoes, tamanho_max) -> list[Path]` — percorre as partes MIME (`Content-Disposition: attachment`), aplica filtro de extensão e tamanho, retorna o que foi salvo.
- `_sanitizar_nome(nome)` — neutraliza *path traversal* (`..\..\windows\x.pdf` → `x.pdf`) e caracteres proibidos.
- `_caminho_disponivel(pasta, nome)` — evita sobrescrita: `relatorio.pdf` → `relatorio (1).pdf`.

### 5.7 `email_automation/responder.py`

- `enviar_confirmacao(...) -> bool` — responde ao `Reply-To` (ou `From`), com assunto `Re: ...`, encadeada via `In-Reply-To`/`References`, listando os anexos salvos.
- `deve_responder(mensagem, email_proprio) -> bool` — barreira anti-loop: suprime a resposta para mensagens com `Auto-Submitted`, remetentes `no-reply`/`mailer-daemon` e para a própria conta. A resposta enviada leva `Auto-Submitted: auto-replied`, sinalizando a outras automações que não devem respondê-la.

### 5.8 `email_automation/contacts.py` *(pandas para CSV · openpyxl para Excel)*

- `carregar_contatos(caminho) -> pd.DataFrame` — despacha por extensão: `.csv` vai para `pd.read_csv` (com detecção automática de separador e BOM do Excel); `.xlsx`/`.xlsm` vai para `_ler_xlsx_com_openpyxl()`. Os dois caminhos convergem no mesmo `DataFrame` e passam pela mesma limpeza, descrita em [§7](#7-lista-de-contatos). Lança `ErroDeContatos` se o arquivo faltar, o formato não for suportado, faltarem colunas obrigatórias ou não restar contato válido. `.xls` (formato antigo do Excel) é explicitamente rejeitado — openpyxl não o lê; a orientação é salvar como `.xlsx`.
- `_ler_xlsx_com_openpyxl(caminho) -> pd.DataFrame` — abre a planilha com `openpyxl.load_workbook(data_only=True, read_only=True)`, lê a aba ativa linha a linha via `iter_rows(values_only=True)`, usa a primeira linha como cabeçalho e aplica `_formatar_celula()` em cada valor antes de montar o `DataFrame`.
- `_formatar_celula(valor) -> str | None` — converte o tipo nativo da célula do openpyxl em texto de exibição: `datetime`/`date` → `dd/mm/aaaa` (ou `dd/mm/aaaa HH:MM` se houver horário); `bool` → `"Sim"/"Não"`; `float` inteiro (`42.0`) → `"42"`, sem o `.0`; qualquer outro valor → `str(valor).strip()`. É isso que preserva o CEP com zero à esquerda e evita datas cruas no corpo do e-mail.
- `variaveis_do_contato(contato) -> dict` — converte a linha em dicionário de variáveis; valores ausentes viram string vazia (para nunca injetar `"nan"` no corpo do e-mail) e deriva `primeiro_nome`.
- `COLUNAS_OBRIGATORIAS` = `("nome", "email")`.

### 5.9 `email_automation/template.py`

- `validar_template(texto, colunas)` — verifica todas as variáveis do modelo contra as colunas disponíveis; lança `ErroDeTemplate` listando as desconhecidas e as válidas.
- `personalizar(texto, variaveis) -> str` — substitui os marcadores pelos dados do contato.
- `extrair_variaveis(texto) -> set[str]` — nomes das variáveis usadas no modelo.

### 5.10 `email_automation/dispatcher.py` *(email.mime + smtplib)*

Motor de envio compartilhado por `campaign.py` (disparo) e `report.py` (relatório diário).

- `carregar_anexos(caminhos) -> list[tuple]` — lê cada arquivo **uma vez** e detecta o tipo MIME (`mimetypes`). Lança `ErroDeAnexo` se algum não existir. *Motivo:* numa campanha de 500 contatos, reler o mesmo PDF 500 vezes é desperdício de I/O.
- `montar_mensagem(...) -> MIMEMultipart` — monta a estrutura:

  ```
  multipart/mixed
  ├── multipart/alternative
  │   ├── text/plain   (fallback)
  │   └── text/html    (quando fornecido)
  └── anexos (application/pdf, image/png, ...)
  ```

  Define `From` com nome de exibição (`formataddr`), `Date`, `Message-ID` e assunto/corpo em UTF-8.
- `Disparador(...)` — *context manager* que mantém **uma** conexão SMTP autenticada para todos os envios de uma execução (abrir uma por destinatário é lento e parece tráfego suspeito aos provedores), com reconexão automática se o servidor derrubar a conexão no meio do processo.
  - `enviar(...) -> ResultadoEnvio` — **nunca levanta exceção por falha de envio**: um endereço recusado vira status `falha` no relatório e a execução continua.
  - `modo_teste=True` — monta as mensagens mas não conecta nem envia.
- `ResultadoEnvio` — dataclass: `email`, `nome`, `status` (`enviado`/`simulado`/`falha`), `detalhe`, `anexos`.
- `aguardar_intervalo(segundos)` — pausa entre envios (limites de taxa dos provedores).

### 5.11 `email_automation/campaign.py`

- `executar_campanha(config, caminho_contatos, assunto, corpo, corpo_html, anexos, modo_teste, limite) -> list[ResultadoEnvio]` — o fluxo completo da [§3](#3-subsistema-de-disparo).
- `salvar_relatorio(resultados, pasta, prefixo="disparo") -> Path` — grava o CSV via pandas. O parâmetro `prefixo` é o que permite ao `report.py` reutilizar esta função gerando `relatorio_diario_*.csv` em vez de `disparo_*.csv`.

### 5.12 `email_automation/report.py` *(email.mime + smtplib, HTML nativo)*

- `montar_corpo_html(titulo, data_referencia, mensagem, indicadores=None, nome_anexo="") -> str` — monta o e-mail completo em HTML via f-strings: cabeçalho colorido, parágrafos, tabela opcional de indicadores e nota do anexo. Layout baseado em tabelas com estilos **inline**, o padrão mais compatível entre clientes de e-mail (muitos ignoram `<style>` no `<head>`).
- `montar_corpo_texto(...) -> str` — mesma informação em texto puro, como fallback (`multipart/alternative`).
- `enviar_relatorio(config, destinatarios, caminho_pdf, titulo, mensagem, indicadores, modo_teste) -> list[ResultadoEnvio]` — orquestra: valida entrada → carrega o PDF → monta HTML/texto → envia via `Disparador` a cada destinatário → grava o relatório de entrega.
- `ErroDeRelatorio` — lançada sem destinatários, sem PDF configurado, ou se o anexo não tiver extensão `.pdf`.

### 5.13 `email_automation/scheduler.py` *(schedule)*

- `validar_horario(horario) -> str` — confere o formato 24h `HH:MM` antes de repassar à biblioteca `schedule`, para dar um erro em português em vez de uma exceção interna da lib.
- `agendar_diario(horario, tarefa) -> schedule.Job` — `schedule.every().day.at(horario).do(tarefa)`.
- `executar_agendador(intervalo_verificacao=30)` — `while True: schedule.run_pending(); time.sleep(...)`. Roda até `Ctrl+C`.
- `ErroDeAgendamento` — horário fora do formato `HH:MM` (24h).

### 5.14 `email_automation/logger.py`

- `configurar_logger(pasta_logs, nivel) -> Logger` — logger único (`automacao_email`) para arquivo (UTF-8) e console. Idempotente: chamadas repetidas não duplicam handlers.

## 6. Configuração (config.ini)

| Seção | Chave | Padrão | Descrição |
|---|---|---|---|
| `[imap]` | `servidor` / `porta` | `imap.gmail.com` / `993` | Servidor de leitura (SSL) |
| `[smtp]` | `servidor` / `porta` | `smtp.gmail.com` / `587` | Servidor de envio (STARTTLS) |
| `[credenciais]` | `email` / `senha` | — (obrigatório) | Conta e senha de aplicativo |
| `[anexos]` | `pasta_destino` | `anexos` | Destino dos anexos recebidos |
| | `extensoes_permitidas` | `.pdf, .docx, .xlsx` | O que é "anexo importante" |
| | `tamanho_maximo_mb` | `25` | Limite por anexo recebido |
| `[resposta]` | `mensagem` | `Recebido...` | Corpo da confirmação |
| `[execucao]` | `modo_continuo` | `false` | Loop contínuo do recebimento |
| | `intervalo_segundos` | `300` | Intervalo entre ciclos |
| `[disparo]` | `nome_remetente` | `""` | Nome exibido na caixa do contato |
| | `lista_contatos` | `contatos.csv` | Lista padrão da campanha |
| | `pasta_relatorios` | `relatorios` | Onde os relatórios são gravados |
| | `intervalo_envio_segundos` | `2` | Pausa entre envios |
| | `anexos_padrao` | `""` | Anexos fixos (separados por vírgula) |
| `[relatorio]` | `destinatarios` | `""` | E-mails que recebem o relatório (separados por vírgula) |
| | `pdf_padrao` | `""` | Caminho do PDF anexado por padrão |
| | `horario_envio` | `""` | Horário do agendamento diário (24h `HH:MM`); vazio = sem agendamento automático |
| | `titulo` | `Relatório Diário` | Título exibido no cabeçalho do e-mail |
| | `mensagem` | `Segue em anexo...` | Texto do corpo (parágrafos separados por linha em branco) |

**Servidores mais comuns:**

| Provedor | IMAP | SMTP |
|---|---|---|
| Gmail | `imap.gmail.com:993` | `smtp.gmail.com:587` |
| Outlook / Microsoft 365 | `outlook.office365.com:993` | `smtp.office365.com:587` |
| Yahoo | `imap.mail.yahoo.com:993` | `smtp.mail.yahoo.com:587` |

## 7. Lista de contatos

Formatos aceitos: **`.xlsx`/`.xlsm`** (lidos diretamente com `openpyxl`) e **`.csv`** (lido com `pandas`). O formato antigo `.xls` não é suportado. Colunas obrigatórias: **`nome`** e **`email`**. Toda coluna extra vira variável de personalização — inclusive em uma campanha com centenas de linhas.

**Planilha Excel** (`contatos.xlsx`, ver `contatos.example.xlsx` no repositório):

| nome | email | empresa | cidade | data_reuniao |
|---|---|---|---|---|
| Maria Silva | maria@empresa.com | Empresa Exemplo | Porto Alegre | 20/07/2026 |

**CSV equivalente:**

```csv
nome,email,empresa,cidade
Maria Silva,maria@empresa.com,Empresa Exemplo,Porto Alegre
João Pereira,joao@outra.com,Outra S/A,São Paulo
```

**Formatação de células aplicada pelo openpyxl na leitura do Excel** (antes mesmo da limpeza abaixo):

| Tipo da célula no Excel | Como chega no e-mail |
|---|---|
| Data (`datetime.date`) | `dd/mm/aaaa`, ex.: `20/07/2026` |
| Data e hora (`datetime.datetime`) | `dd/mm/aaaa HH:MM`, ex.: `05/01/2026 14:30` |
| Número inteiro guardado como float (`42.0`) | `"42"` — sem o `.0` |
| Número decimal (`7.5`) | `"7.5"` — preservado |
| Texto com zero à esquerda (`01310-100`) | `"01310-100"` — preservado (não vira `1310.0`) |
| Verdadeiro/Falso | `"Sim"`/`"Não"` |

**Limpeza automática aplicada em seguida, igual para CSV e Excel** (tudo registrado no log):

| Problema na planilha | Tratamento |
|---|---|
| `" Nome Completo "` como cabeçalho | Normalizado para `nome_completo` (minúsculo, sem espaços) |
| Espaços sobrando nas células | Removidos |
| Linhas totalmente vazias | Descartadas |
| `MARIA@Empresa.com` | Convertido para minúsculas |
| E-mail repetido | Mantida a primeira ocorrência |
| E-mail malformado (`isso-nao-e-email`) | Descartado, com aviso no log |
| Nome em branco | Vira `Prezado(a)` |
| BOM do Excel no CSV | Ignorado (`utf-8-sig`) |

Se nenhum contato válido restar, a campanha é abortada antes de qualquer envio.

**Escala:** testado com 300 linhas em uma planilha `.xlsx`, lidas e prontas para disparo em menos de 0,1s, graças ao modo `read_only` do openpyxl (itera a planilha sem carregá-la inteira em memória).

## 8. Personalização do texto

Marcadores no formato `{coluna}` no **assunto**, no **corpo** e no **HTML** (usados no disparo em massa):

```
Olá, {primeiro_nome}!
Espero que esteja tudo bem na {empresa}, aí em {cidade}.
```

| Variável | Origem |
|---|---|
| `{nome}`, `{email}` | Colunas obrigatórias |
| `{primeiro_nome}` | **Derivada** — primeira palavra de `nome` ("Maria Silva" → "Maria") |
| `{empresa}`, `{cidade}`, ... | Qualquer coluna extra da sua lista |

Variável inexistente → `ErroDeTemplate` **antes do primeiro envio**, listando o que está disponível.

**Template HTML** (`--html`, ex.: `modelos/proposta.html` no repositório) — um arquivo `.html` completo, com estilo próprio (layout em tabelas, cores, botão de ação), onde as mesmas variáveis `{coluna}` funcionam normalmente:

```html
<p>Olá, {primeiro_nome}!</p>
<p>Espero que esteja tudo bem na {empresa}, aí em {cidade}.</p>
```

O `--corpo` em texto puro continua obrigatório mesmo quando `--html` é usado: ele vira o *fallback* do `multipart/alternative` para clientes de e-mail que não renderizam HTML.

> O relatório diário **não** usa este mecanismo de `{variável}` — o corpo é montado programaticamente por `report.montar_corpo_html()`, a partir de título, mensagem e indicadores passados como argumentos.

## 9. Anexos

O disparador combina duas origens de anexo:

| Origem | Como configurar | Aplica-se a |
|---|---|---|
| **Fixos da campanha** | `--anexos a.pdf b.xlsx` ou `anexos_padrao` no config | Todos os contatos |
| **Individuais por contato** | Coluna `anexo` na lista (vários separados por `;`) | Só àquele contato |

Exemplo de lista com anexo individual — cada cliente recebe **seu** boleto, e todos recebem o catálogo:

```csv
nome,email,anexo
Maria Silva,maria@empresa.com,boletos/maria.pdf
João Pereira,joao@outra.com,boletos/joao.pdf;extratos/joao.xlsx
```

O tipo MIME é detectado automaticamente pela extensão; desconhecidos viram `application/octet-stream`. Anexo individual inexistente gera `falha` **apenas** para aquele contato.

O relatório diário usa um único anexo — o PDF informado em `--pdf` ou `relatorio.pdf_padrao` — enviado a todos os destinatários da lista. O sistema **exige extensão `.pdf`**; qualquer outra extensão gera `ErroDeRelatorio` antes de qualquer envio. A geração do PDF em si é responsabilidade externa (exportação de outra ferramenta, planilha, etc.) — o sistema cuida de formatar o e-mail e anexá-lo.

## 10. Formatação HTML do relatório

`report.montar_corpo_html()` gera o e-mail sem depender de nenhum arquivo `.html` externo — diferente do `--html` do disparador, aqui o HTML é **código Python**, o que facilita gerar conteúdo dinâmico (ex.: uma tabela de indicadores calculados na hora).

Estrutura gerada:

```
┌───────────────────────────────────────────┐
│  ▓▓▓ Cabeçalho (cor sólida) ▓▓▓            │  ← título + data de referência
│  Relatório Diário                          │
│  15/07/2026 08:00                          │
├───────────────────────────────────────────┤
│  Parágrafo 1 do corpo                      │
│  Parágrafo 2 do corpo                      │
│                                             │
│  ┌─────────────────┬───────────────────┐  │
│  │ Pedidos         │             128   │  │  ← tabela de indicadores (opcional)
│  │ Faturamento     │      R$ 42.500    │  │
│  └─────────────────┴───────────────────┘  │
│                                             │
│  📎 Anexo: fechamento.pdf                  │
├───────────────────────────────────────────┤
│  Mensagem enviada automaticamente...       │  ← rodapé
└───────────────────────────────────────────┘
```

**Como fornecer o conteúdo:**

| Elemento | Fonte |
|---|---|
| Título | `--titulo` ou `relatorio.titulo` no config |
| Data de referência | Gerada automaticamente (`datetime.now()`) |
| Parágrafos | `--mensagem` ou `--mensagem-arquivo`; parágrafos separados por linha em branco |
| Tabela de indicadores | `--indicador Chave=Valor` (repetível), ex.: `--indicador "Pedidos=128"` |
| Nome do anexo | Extraído automaticamente do PDF enviado |

Cada envio gera **duas versões** do corpo (`multipart/alternative`): a HTML (o que a maioria dos clientes exibe) e uma em texto puro equivalente, montada por `montar_corpo_texto()`, para clientes que não renderizam HTML.

## 11. Agendamento

O horário de disparo é **definido pelo usuário**, nunca fixo no código: via `--agendar HH:MM` na linha de comando ou `horario_envio` no `config.ini`. A precedência é CLI > config.

```bash
python relatorio.py --pdf fechamento.pdf --agendar 08:00
```

Internamente, `scheduler.agendar_diario()` chama `schedule.every().day.at("08:00").do(tarefa)` e `scheduler.executar_agendador()` mantém um laço `schedule.run_pending()` a cada 30 segundos — leve o bastante para rodar indefinidamente em uma máquina ou servidor dedicado.

**Regras de resolução do horário em `relatorio.py`:**

| Situação | Comportamento |
|---|---|
| `--agora` informado | Envia uma vez, ignora qualquer horário configurado |
| `--agendar HH:MM` informado | Agenda nesse horário (sobrepõe o config) |
| Nem `--agora` nem `--agendar`, mas `horario_envio` preenchido no config | Agenda nesse horário |
| Nada configurado | Envia uma vez e encerra (comportamento do `--agora`) |
| `--agendar` + `--enviar-ao-iniciar` | Agenda **e** dispara um envio imediato ao iniciar o processo |

**Formato exigido:** 24 horas, `HH:MM` (ex.: `08:00`, `18:30`). `07:00 AM` ou `8:00` (sem zero à esquerda) são rejeitados com uma mensagem explicando o formato esperado — a validação ocorre **antes** de qualquer tentativa de envio.

**Executar em segundo plano:** como o processo precisa ficar de pé para o agendamento funcionar, em produção normalmente ele roda como serviço (Task Scheduler no Windows, `systemd`/`supervisor` no Linux, ou dentro de um container). Alternativamente, use `--agora` chamado por um agendador externo (cron, Agendador de Tarefas do Windows) todo dia no horário desejado — nesse caso `scheduler.py` não entra em ação.

## 12. Relatórios de entrega (CSV)

Toda execução de disparo ou de relatório diário grava um CSV em `relatorios/` (UTF-8 com BOM, abre direto no Excel):

| Arquivo | Gerado por |
|---|---|
| `disparo_AAAAMMDD_HHMMSS.csv` | `disparador.py` (campanha personalizada) |
| `relatorio_diario_AAAAMMDD_HHMMSS.csv` | `relatorio.py` (relatório diário) — um arquivo por disparo, inclusive nos agendados |

| Coluna | Conteúdo |
|---|---|
| `email` / `nome` | Identificação do destinatário |
| `status` | `enviado`, `simulado` (modo teste) ou `falha` |
| `detalhe` | Motivo da falha (ex.: `550 5.1.1 User unknown`) |
| `anexos` | Arquivos anexados àquela mensagem |

**Reenviar apenas as falhas (disparo):** filtre o relatório por `status == falha` no Excel, salve como nova lista e rode `python disparador.py --contatos falhas.csv ...`.

## 13. Tratamento de erros e confiabilidade

| Cenário | Comportamento |
|---|---|
| `config.ini` ausente, malformado ou incompleto | Mensagem orientativa, saída 1, sem stack trace |
| Lista de contatos ausente ou sem colunas obrigatórias | `ErroDeContatos`; campanha abortada com zero envios |
| Modelo com variável inexistente | `ErroDeTemplate`; campanha abortada com zero envios |
| Anexo fixo inexistente (disparo) | `ErroDeAnexo`; campanha abortada com zero envios |
| Contato com e-mail inválido | Removido na limpeza, com aviso no log |
| **Endereço recusado pelo servidor** | `falha` no relatório; **a execução continua** para os demais |
| Conexão SMTP cai no meio do processo | Reconecta automaticamente e reenvia a mensagem |
| Erro ao processar **um** e-mail recebido | Registrado; e-mail fica não lido; os demais seguem |
| Anexo recebido fora do filtro | Ignorado e registrado (não é erro) |
| Relatório diário sem destinatários/PDF | `ErroDeRelatorio`; nada é enviado |
| Anexo do relatório com extensão diferente de `.pdf` | `ErroDeRelatorio`; nada é enviado |
| Horário de agendamento inválido | `ErroDeAgendamento`; processo não inicia |
| **Envio agendado falha num dia específico** | Registrado no log; o processo continua de pé para o próximo agendamento |
| `Ctrl+C` | Encerramento limpo, com log de interrupção |

**Semântica de entrega:**

- *Recebimento:* **at-least-once** — em falha entre responder e marcar como lido, o remetente pode receber duas confirmações; preferível a perder mensagens.
- *Disparo:* **at-most-once por execução** — não há reenvio automático; o relatório é a fonte da verdade para reenvio manual e deliberado.
- *Relatório diário agendado:* **best-effort por dia** — se um envio falhar, ele não é reenviado automaticamente naquele dia, mas o agendamento do dia seguinte ocorre normalmente.

## 14. Segurança

- **Credenciais fora do código:** vivem só no `config.ini`, que está no `.gitignore` — junto com `contatos.csv`, `anexos/`, `logs/` e `relatorios/`, que contêm dados pessoais de terceiros.
- **Senha de aplicativo:** revogável e de escopo limitado; Gmail/Outlook bloqueiam senha comum em apps de terceiros.
- **Criptografia em trânsito:** `IMAP4_SSL` (993) e `STARTTLS` (587).
- **Sanitização de nomes de anexo:** impede *path traversal* na gravação.
- **Filtro de extensões:** bloqueia executáveis por padrão no recebimento (só entra o que está na lista); o relatório diário só aceita `.pdf`.
- **Anti-loop:** não responde automações + marca a própria resposta como `auto-replied`.
- **Anti-spam:** intervalo configurável entre envios, respeitando limites do provedor.
- **HTML sem execução de código:** o corpo HTML é montado por *string formatting* simples (f-strings), sem `eval`/`exec` e sem inserir HTML vindo de fontes externas não confiáveis — os únicos dados injetados são título, mensagem e indicadores fornecidos pelo próprio operador via CLI/config.

> **⚖️ Uso responsável:** dispare apenas para contatos que consentiram em receber suas mensagens (LGPD). Ofereça forma de descadastro e respeite os limites diários do provedor (Gmail gratuito: ~500 destinatários/dia).

## 15. Logs

Arquivo: `logs/automacao.log` (criado automaticamente), espelhado no console.

```
15/07/2026 08:00:01 | INFO     | automacao_email | Envio agendado para todos os dias às 08:00.
15/07/2026 08:00:01 | INFO     | automacao_email | Agendador em execução — pressione Ctrl+C para interromper.
15/07/2026 08:00:00 | INFO     | automacao_email | Anexo carregado: fechamento.pdf (842.1 KB)
15/07/2026 08:00:00 | INFO     | automacao_email | === Relatório diário: 2 destinatário(s), anexo 'fechamento.pdf' ===
15/07/2026 08:00:00 | INFO     | automacao_email | [1/2] Enviando relatório para diretoria@empresa.com...
15/07/2026 08:00:01 | INFO     | automacao_email | Enviado para diretoria@empresa.com <diretoria@empresa.com>.
15/07/2026 08:00:03 | INFO     | automacao_email | === Relatório diário concluído: 2 enviado(s), 0 falha(s). ===
15/07/2026 08:00:03 | INFO     | automacao_email | Relatório salvo em: relatorios\relatorio_diario_20260715_080003.csv
```

## 16. Solução de problemas

| Sintoma | Causa provável | Solução |
|---|---|---|
| `[AUTHENTICATIONFAILED]` no login | Senha comum em vez de senha de aplicativo | Gere uma senha de aplicativo no provedor |
| `Arquivo de configuração não encontrado` | `config.ini` não criado | Copie `config.example.ini` → `config.ini` |
| `Lista de contatos não encontrada` | `contatos.csv` não criado | Copie `contatos.example.csv` → `contatos.csv` |
| `não possui a(s) coluna(s) obrigatória(s)` | Cabeçalho diferente de `nome`/`email` | Renomeie as colunas na planilha |
| `O modelo usa variável(is) que não existe(m)` | Marcador sem coluna correspondente | Corrija o modelo ou adicione a coluna |
| `ModuleNotFoundError: pandas`, `openpyxl` ou `schedule` | Dependências não instaladas | `pip install -r requirements.txt` |
| `Formato de lista não suportado: '.xls'` | Excel antigo (`.xls`); openpyxl só lê `.xlsx`/`.xlsm` | No Excel: Salvar como → `.xlsx` |
| Data aparece crua no e-mail (ex.: `2026-07-15 00:00:00`) | Só ocorre vindo de CSV, que não tem tipos de célula; no Excel `.xlsx` a data já sai formatada `dd/mm/aaaa` | Formate a data como texto (`dd/mm/aaaa`) antes de exportar o CSV, ou use `.xlsx` |
| Aparece "nan" no corpo do e-mail | Célula vazia na planilha | Já tratado: vira string vazia — verifique se a coluna existe |
| Muitas falhas `550`/`421` seguidas | Limite de envio do provedor | Aumente `intervalo_envio_segundos`; divida a campanha |
| Campanha marcada como spam | Rajada de envios, conteúdo genérico | Aumente o intervalo; personalize de verdade; use domínio próprio com SPF/DKIM |
| Anexo esperado não foi salvo (recebimento) | Extensão fora da lista, acima do limite, ou imagem *inline* | Ajuste `extensoes_permitidas`/`tamanho_maximo_mb` e confira o log |
| Resposta não enviada a certo remetente | Barreira anti-loop | Intencional; ver log ("Resposta suprimida") |
| `Horário de agendamento inválido` | Formato diferente de `HH:MM` 24h | Use dois dígitos e dois-pontos, ex.: `08:00`, não `8h` ou `8:00 AM` |
| `Nenhum PDF informado` | Faltou `--pdf` e `pdf_padrao` no config | Informe um dos dois |
| `O relatório diário exige um anexo .pdf` | Arquivo com outra extensão | Anexe um `.pdf`; converta o documento antes |
| Relatório agendado nunca dispara | Processo foi encerrado (terminal fechado, máquina hibernou) | Rode como serviço/tarefa do sistema operacional, não em um terminal solto |
| Acentos corrompidos no console do Windows | Console sem UTF-8 | `chcp 65001` antes, ou consulte o arquivo de log |

## 17. Como estender

- **Novos critérios de "anexo importante"** — a lógica está isolada em `baixar_anexos_importantes()`; adicione filtros por remetente ou palavra-chave.
- **Organizar anexos por remetente/data** — altere `_caminho_disponivel()` para criar subpastas (`anexos/2026-07/cliente@empresa.com/`).
- **Semântica exactly-once no recebimento** — persista os `Message-ID` processados (arquivo ou SQLite) e consulte antes de responder.
- **Reenvio automático das falhas** — leia o último relatório em `campaign.py` e refaça a campanha filtrando `status == "falha"`.
- **Novas fontes de contatos** — `carregar_contatos()` só precisa devolver um DataFrame com `nome` e `email`; troque a leitura por uma consulta SQL ou API de CRM sem tocar no resto.
- **Gerar o PDF automaticamente** — hoje `relatorio.py` espera um PDF pronto; plugue uma etapa antes do envio que gere o arquivo (ex.: exportando um DataFrame com `reportlab`/`weasyprint`) e passe o caminho resultante para `enviar_relatorio()`.
- **Mais de um horário por dia** — chame `scheduler.agendar_diario()` mais de uma vez antes de `executar_agendador()`; a biblioteca `schedule` suporta múltiplos jobs simultâneos.
- **Indicadores calculados automaticamente** — monte o dicionário de `--indicador` a partir de uma consulta SQL/planilha em vez de digitá-lo na linha de comando.
- **Outros canais** — crie um módulo irmão de `responder.py`/`report.py` (webhook, Telegram, Slack).

---

*Documentação atualizada em julho/2026 · Automação de E-mail v4.0.0*
