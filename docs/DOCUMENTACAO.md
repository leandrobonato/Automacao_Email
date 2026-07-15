# Documentação Técnica — Automação de E-mail

> Versão 1.0.0 · Python 3.10+ · Sem dependências externas

Este documento descreve a arquitetura, os módulos, o fluxo de dados e as decisões técnicas da aplicação. Para visão geral e instruções rápidas de uso, consulte o [README](../README.md).

---

## Índice

1. [Visão geral da arquitetura](#1-visão-geral-da-arquitetura)
2. [Fluxo de execução](#2-fluxo-de-execução)
3. [Referência dos módulos](#3-referência-dos-módulos)
4. [Configuração (config.ini)](#4-configuração-configini)
5. [Tratamento de erros e confiabilidade](#5-tratamento-de-erros-e-confiabilidade)
6. [Segurança](#6-segurança)
7. [Logs](#7-logs)
8. [Solução de problemas](#8-solução-de-problemas)
9. [Como estender](#9-como-estender)

---

## 1. Visão geral da arquitetura

A aplicação segue o princípio de **responsabilidade única**: cada módulo cuida de uma etapa do processo, e o `main.py` apenas orquestra.

```
┌─────────────────────────────────────────────────────────┐
│                        main.py                          │
│              (orquestração e ciclo de vida)             │
└──────┬──────────┬──────────────┬──────────────┬─────────┘
       │          │              │              │
┌──────▼─────┐ ┌──▼──────────┐ ┌─▼───────────┐ ┌▼──────────┐
│ config.py  │ │imap_client. │ │attachments. │ │responder. │
│            │ │     py      │ │     py      │ │    py     │
│ Lê e valida│ │ Conecta,    │ │ Filtra e    │ │ Monta e   │
│ config.ini │ │ busca não   │ │ salva       │ │ envia o   │
│            │ │ lidos,marca │ │ anexos      │ │ "Recebido"│
│            │ │ como lido   │ │             │ │           │
└────────────┘ └─────────────┘ └─────────────┘ └───────────┘
                      │                              │
                 [ imaplib ]                    [ smtplib ]
                      └────────── [ email ] ─────────┘
                            (parsing MIME comum)
```

Todos os módulos compartilham o mesmo logger (`logger.py`), configurado uma única vez na inicialização.

## 2. Fluxo de execução

Cada ciclo de processamento executa os passos abaixo:

| # | Etapa | Módulo | Detalhe |
|---|-------|--------|---------|
| 1 | Carregar configuração | `config.py` | Valida credenciais e aplica padrões |
| 2 | Conectar ao IMAP | `imap_client.py` | `IMAP4_SSL` + `LOGIN` + `SELECT INBOX` |
| 3 | Buscar não lidos | `imap_client.py` | `UID SEARCH UNSEEN` |
| 4 | Baixar cada mensagem | `imap_client.py` | `UID FETCH (BODY.PEEK[])` — **não** marca como lida |
| 5 | Extrair anexos importantes | `attachments.py` | Filtro por extensão e tamanho; nome sanitizado |
| 6 | Responder "Recebido" | `responder.py` | SMTP + STARTTLS, encadeada na conversa |
| 7 | Marcar como lida | `imap_client.py` | `UID STORE +FLAGS (\Seen)` — só após sucesso |
| 8 | Aguardar próximo ciclo | `main.py` | Apenas no modo contínuo |

**Ponto-chave de confiabilidade:** o passo 7 só acontece se os passos 5 e 6 concluírem sem exceção. Uma falha em qualquer ponto mantém o e-mail como *não lido*, garantindo reprocessamento no próximo ciclo (comportamento *at-least-once*).

## 3. Referência dos módulos

### 3.1 `main.py`

Ponto de entrada. Interpreta argumentos de linha de comando, carrega a configuração e executa o ciclo de processamento (único ou contínuo).

**Argumentos de linha de comando:**

| Argumento | Padrão | Descrição |
|---|---|---|
| `--config CAMINHO` | `config.ini` | Usa um arquivo de configuração alternativo |
| `--continuo` | desligado | Executa em loop, no intervalo definido no config |

**Funções:**

- `processar_caixa_de_entrada(config) -> int` — executa um ciclo completo e retorna o número de e-mails processados com sucesso. Erros em um e-mail individual são registrados e **não interrompem** o processamento dos demais.
- `main() -> int` — ciclo de vida da aplicação; retorna o código de saída do processo (0 = sucesso, 1 = erro fatal).

### 3.2 `email_automation/config.py`

Carrega o `config.ini` com `configparser` e o converte no dataclass `Configuracao`, aplicando valores padrão para campos opcionais e validando os obrigatórios.

- `Configuracao` — dataclass com todos os parâmetros tipados (servidores, credenciais, filtros de anexo, mensagem de resposta e modo de execução).
- `carregar_configuracao(caminho) -> Configuracao` — lança `ErroDeConfiguracao` com mensagem orientativa se o arquivo não existir ou as credenciais não estiverem preenchidas.
- `ErroDeConfiguracao` — exceção específica de configuração, tratada no `main.py` sem *stack trace* (erro de usuário, não de programa).

### 3.3 `email_automation/imap_client.py`

Encapsula toda a comunicação IMAP na classe `ClienteIMAP`, utilizável como *context manager* (garante `logout` mesmo em caso de erro).

- `ClienteIMAP(servidor, porta, usuario, senha)`
  - `conectar()` / `desconectar()` — abre sessão `IMAP4_SSL` e a encerra com segurança.
  - `buscar_nao_lidos() -> list[tuple[bytes, Message]]` — retorna pares `(uid, mensagem)`. Usa `BODY.PEEK[]` para que a leitura **não** altere a flag de não lido.
  - `marcar_como_lido(uid)` — adiciona a flag `\Seen` via `UID STORE`.
- `decodificar_cabecalho(valor) -> str` — decodifica cabeçalhos RFC 2047 (ex.: assuntos com acentos codificados em Base64/quoted-printable), tolerante a charsets inválidos (`errors="replace"`).

**Por que UID e não números de sequência?** Números de sequência mudam quando mensagens são apagadas durante a sessão; UIDs são estáveis, eliminando o risco de marcar a mensagem errada como lida.

### 3.4 `email_automation/attachments.py`

Extrai e persiste os anexos considerados importantes.

- `baixar_anexos_importantes(mensagem, pasta_destino, extensoes_permitidas, tamanho_maximo_bytes) -> list[Path]`
  - Percorre as partes MIME com `Message.walk()` e considera anexo toda parte com `Content-Disposition: attachment`;
  - Aplica o filtro de **extensão** (lista configurável) e de **tamanho máximo**;
  - Retorna os caminhos dos arquivos efetivamente salvos.
- `_sanitizar_nome(nome)` — remove separadores de caminho e caracteres proibidos no Windows, neutralizando tentativas de *path traversal* (ex.: um anexo chamado `..\..\windows\arquivo.pdf`).
- `_caminho_disponivel(pasta, nome)` — evita sobrescrita: se `relatorio.pdf` existir, salva como `relatorio (1).pdf`.

### 3.5 `email_automation/responder.py`

Monta e envia a confirmação de recebimento.

- `enviar_confirmacao(servidor, porta, usuario, senha, mensagem_original, texto_resposta, anexos_salvos) -> bool`
  - Destinatário: `Reply-To` da mensagem original, ou `From` na ausência dele;
  - Assunto: `Re: <assunto original>` (sem duplicar o prefixo);
  - Encadeamento: define `In-Reply-To` e `References` para a resposta aparecer na mesma conversa no cliente de e-mail do remetente;
  - Corpo: mensagem configurável + lista dos anexos armazenados;
  - Transporte: `smtplib.SMTP` + `starttls()` (criptografia em trânsito).
- `deve_responder(mensagem, email_proprio) -> bool` — barreira contra loops de resposta automática. Suprime a resposta quando:
  - a mensagem tem cabeçalho `Auto-Submitted` diferente de `no` (é outra automação);
  - o remetente contém `no-reply`, `noreply`, `mailer-daemon`, etc.;
  - o remetente é a própria conta.

  A resposta enviada também carrega `Auto-Submitted: auto-replied`, sinalizando a outras automações que não devem respondê-la.

### 3.6 `email_automation/logger.py`

- `configurar_logger(pasta_logs, nivel) -> Logger` — logger único (`automacao_email`) com dois destinos: `logs/automacao.log` (UTF-8) e console. Idempotente: chamadas repetidas não duplicam handlers.

## 4. Configuração (config.ini)

O arquivo `config.example.ini` documenta todas as opções. Resumo:

| Seção | Chave | Padrão | Descrição |
|---|---|---|---|
| `[imap]` | `servidor` / `porta` | `imap.gmail.com` / `993` | Servidor de leitura (SSL) |
| `[smtp]` | `servidor` / `porta` | `smtp.gmail.com` / `587` | Servidor de envio (STARTTLS) |
| `[credenciais]` | `email` / `senha` | — (obrigatório) | Conta e senha de aplicativo |
| `[anexos]` | `pasta_destino` | `anexos` | Pasta de destino dos downloads |
| | `extensoes_permitidas` | `.pdf, .docx, .xlsx` | O que é "anexo importante" |
| | `tamanho_maximo_mb` | `25` | Limite por anexo |
| `[resposta]` | `mensagem` | `Recebido...` | Corpo da confirmação |
| `[execucao]` | `modo_continuo` | `false` | Loop contínuo liga/desliga |
| | `intervalo_segundos` | `300` | Intervalo entre ciclos |

**Servidores mais comuns:**

| Provedor | IMAP | SMTP |
|---|---|---|
| Gmail | `imap.gmail.com:993` | `smtp.gmail.com:587` |
| Outlook / Microsoft 365 | `outlook.office365.com:993` | `smtp.office365.com:587` |
| Yahoo | `imap.mail.yahoo.com:993` | `smtp.mail.yahoo.com:587` |

## 5. Tratamento de erros e confiabilidade

| Cenário | Comportamento |
|---|---|
| `config.ini` ausente ou incompleto | Mensagem orientativa e saída com código 1 (sem stack trace) |
| Falha de conexão/login IMAP | Erro registrado; no modo contínuo, nova tentativa no próximo ciclo |
| Erro ao processar **um** e-mail | Registrado com stack trace; e-mail permanece não lido; os demais seguem sendo processados |
| Anexo com extensão não permitida ou acima do limite | Ignorado e registrado (não é erro) |
| Falha no envio SMTP | Exceção propaga → e-mail **não** é marcado como lido → reprocessado depois |
| `Ctrl+C` | Encerramento limpo, com log de interrupção |

**Semântica de entrega:** *at-least-once*. Em caso de falha entre o envio da resposta e a marcação como lido, o remetente pode receber duas confirmações no ciclo seguinte — preferível a perder mensagens. Para semântica *exactly-once*, ver [§9](#9-como-estender).

## 6. Segurança

- **Credenciais fora do código:** vivem apenas no `config.ini`, que está no `.gitignore`.
- **Senha de aplicativo:** Gmail e Outlook bloqueiam login por senha comum em apps de terceiros; a senha de aplicativo é revogável e de escopo limitado.
- **Criptografia em trânsito:** `IMAP4_SSL` (porta 993) na leitura e `STARTTLS` (porta 587) no envio.
- **Sanitização de nomes de anexo:** impede *path traversal* e caracteres inválidos no sistema de arquivos.
- **Filtro de extensões:** bloqueia por padrão executáveis e scripts (só entra o que estiver na lista).
- **Anti-loop:** dupla proteção (não responde automações + marca a própria resposta como `auto-replied`).

## 7. Logs

Arquivo: `logs/automacao.log` (criado automaticamente). Formato:

```
14/07/2026 09:00:01 | INFO     | automacao_email | Conectando ao servidor IMAP imap.gmail.com:993...
14/07/2026 09:00:02 | INFO     | automacao_email | 3 e-mail(s) não lido(s) encontrado(s).
14/07/2026 09:00:03 | INFO     | automacao_email | Anexo salvo: anexos\relatorio.pdf (245.3 KB)
14/07/2026 09:00:04 | INFO     | automacao_email | Confirmação enviada com sucesso para cliente@empresa.com.
14/07/2026 09:00:05 | INFO     | automacao_email | Ciclo concluído: 3 e-mail(s) processado(s).
```

## 8. Solução de problemas

| Sintoma | Causa provável | Solução |
|---|---|---|
| `[AUTHENTICATIONFAILED]` no login | Senha comum em vez de senha de aplicativo | Gere uma senha de aplicativo no provedor |
| `Arquivo de configuração não encontrado` | `config.ini` não foi criado | Copie `config.example.ini` → `config.ini` |
| Conecta mas não encontra e-mails | Mensagens já marcadas como lidas | Verifique com uma mensagem de teste nova |
| Anexo esperado não foi salvo | Extensão fora da lista, tamanho acima do limite, ou imagem *inline* (não é `attachment`) | Ajuste `extensoes_permitidas` / `tamanho_maximo_mb` e confira o log |
| Resposta não enviada para certo remetente | Barreira anti-loop (no-reply / automação) | Comportamento intencional; ver log ("Resposta suprimida") |
| Acentos corrompidos no log do Windows | Console sem UTF-8 | Execute `chcp 65001` antes, ou consulte o arquivo de log |

## 9. Como estender

A arquitetura modular facilita evoluções comuns:

- **Novos critérios de "anexo importante"** — a lógica está isolada em `baixar_anexos_importantes()`; adicione filtros por remetente, palavra-chave no assunto ou nome do arquivo.
- **Organização por remetente/data** — altere `_caminho_disponivel()` para criar subpastas (ex.: `anexos/2026-07/cliente@empresa.com/`).
- **Semântica exactly-once** — persista os `Message-ID` processados (um arquivo ou SQLite) e consulte antes de responder.
- **Outros canais de notificação** — crie um módulo irmão de `responder.py` (webhook, Telegram, Slack) e chame-o no `main.py`.
- **Classificação inteligente** — encaixe um classificador (regras ou LLM) entre a leitura e o download para rotear e-mails por assunto.

---

*Documentação gerada em julho/2026 · Automação de E-mail v1.0.0*
