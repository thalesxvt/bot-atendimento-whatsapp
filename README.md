# Bot de atendimento no WhatsApp

Bot que responde clientes de um comércio pelo WhatsApp (API oficial da Meta), usando IA (Gemini grátis ou Claude) e as informações de uma ficha da loja (`loja.yaml`). Lembra a conversa, não inventa informação e chama o dono quando precisa.

## Como funciona

```
Cliente no WhatsApp
      │ mensagem
      ▼
Meta (Cloud API) ──webhook──► túnel (cloudflared) ──► bot/main.py (FastAPI)
                                                        │
                                                        ▼
                                              bot/handler.py (regras)
                                               │        │         │
                                       history.py   llm.py    loja.yaml
                                       (SQLite)    (Gemini/    (ficha)
                                                    Claude)
                                                        │
Cliente recebe ◄── Graph API ◄── bot/whatsapp.py ◄──────┘
```

| Arquivo | O que faz |
|---|---|
| `loja.yaml` | Ficha da loja. Trocar de cliente = trocar este arquivo |
| `bot/loja.py` | Transforma a ficha nas instruções da IA |
| `bot/config.py` | Lê as configurações do `.env` |
| `bot/history.py` | Memória: conversas, mensagens repetidas, pausas |
| `bot/llm.py` | Provedores de IA trocáveis |
| `bot/whatsapp.py` | Lê o webhook e envia mensagens |
| `bot/handler.py` | Regras do atendimento |
| `bot/main.py` | Servidor web |
| `bot/simular.py` | Simulador de conversa no terminal |

## Instalação

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Preencha o `.env` (passo a passo abaixo). Rodar os testes:

```powershell
.venv\Scripts\python -m pytest -v
```

## Comandos do dono

O número do bot (Cloud API) não funciona no app do WhatsApp, então a loja fala com o cliente mandando comandos, do número em `OWNER_NUMBER`, para o número do bot:

| Comando | O que faz |
|---|---|
| `/ok <numero> <tempo>` | Confirma o pedido: cliente recebe "Pedido confirmado! ✅ Previsão de entrega: <tempo>." |
| `/msg <numero> <texto>` | Manda qualquer texto pro cliente em nome da loja |
| `/voltar <numero>` | Reativa o bot depois que um humano assumiu |

Os alertas de pedido e de "chamar humano" já chegam com os comandos prontos. Comando errado responde com esta ajuda.

## Simulador (testar sem WhatsApp)

Conversa com o bot pelo terminal, com as mesmas regras, IA e memória (salva em `simulador.db`). Só precisa do `GEMINI_API_KEY` no `.env`.

```powershell
.venv\Scripts\python -m bot.simular
```

- Texto normal: você fala como cliente.
- `/audio`: simula um áudio do cliente.
- `/dono <texto>`: fala como dono (ex.: `/dono /voltar 5511900000001`).
- `/sair`: encerra.

## Ligando no WhatsApp (número de teste, grátis)

> O número de teste da Meta é americano (+1 555). A Meta bloqueia mensagens de números de fora para celulares brasileiros (erro **130497**), então com número de teste o bot recebe as mensagens mas a resposta não chega. Para testar no WhatsApp de verdade com celulares do Brasil, use um número brasileiro na conta (ou o simulador acima).

### 1. Chave da IA
- Gemini: aistudio.google.com → **Get API key** → cole em `GEMINI_API_KEY`.
- Teste: `.venv\Scripts\python -m bot.llm "qual o horário?"`

### 2. App na Meta
1. Entre em **developers.facebook.com** → **Meus apps** → **Criar app**.
2. Escolha o caso de uso de **WhatsApp** / tipo **Empresa** e conclua.
3. No menu do app: **WhatsApp → Configuração da API** (API Setup):
   - Copie o **token de acesso temporário** → `WHATSAPP_TOKEN` (vale ~24h; depois gere outro).
   - Copie o **Phone number ID** (identificação do número de telefone) → `PHONE_NUMBER_ID`.
   - Em **Para** (To), cadastre seu celular como destinatário de teste e confirme o código.
4. **Configurações do app → Básico** → **Chave secreta do app** → `APP_SECRET`.
5. Invente uma senha qualquer → `VERIFY_TOKEN`.
6. `OWNER_NUMBER`: número que recebe os avisos (só dígitos, ex.: `5511999999999`). Precisa estar cadastrado como destinatário de teste. **Use um número diferente do que vai fazer papel de cliente** (mensagens do dono não são respondidas pela IA).

### 3. Subir o bot (dois terminais)

Terminal 1 — servidor:
```powershell
.venv\Scripts\python -m uvicorn bot.main:build_app --factory --port 8000
```

Terminal 2 — túnel (instale uma vez com `winget install --id Cloudflare.cloudflared`):
```powershell
cloudflared tunnel --url http://localhost:8000
```
Copie a URL `https://....trycloudflare.com` que aparecer. Ela muda toda vez que o túnel reinicia.

### 4. Configurar o webhook na Meta
1. **WhatsApp → Configuração** (Configuration) → **Webhook** → **Editar**.
2. URL de callback: `https://SUA-URL.trycloudflare.com/webhook`
3. Token de verificação: o mesmo `VERIFY_TOKEN` do `.env` → **Verificar e salvar**.
4. Em **Campos do webhook**, assine **messages**.
5. Se o webhook verificou mas nenhuma mensagem chega, a conta do WhatsApp (WABA) pode não estar inscrita no seu app. Inscreva com `POST https://graph.facebook.com/v23.0/<WABA_ID>/subscribed_apps` usando o `WHATSAPP_TOKEN` (o WABA_ID é a "Identificação da conta do WhatsApp Business" na Configuração da API).

### 5. Testar
Do celular cadastrado, mande para o número de teste da Meta:
- "oi" → resposta simpática
- "qual o horário?" → horário da ficha
- um áudio → "só consigo ler texto"
- "quero falar com alguém" → aviso pro cliente + aviso pro dono, bot pausado 4h
- do número do dono: `/voltar 5511...` → bot reativado

> Se a mensagem não chegar no bot, confira o terminal 1 (aparece cada webhook) e se o campo **messages** está assinado.

## Trocar para o Claude
No `.env`: `LLM_PROVIDER=claude` e `ANTHROPIC_API_KEY=...` (console.anthropic.com, pago por uso).

## Segurança
- `.env` nunca vai pro git (está no `.gitignore`).
- Com `APP_SECRET` preenchido, o bot recusa webhooks que não foram assinados pela Meta.
- Plano grátis do Gemini pode usar as conversas para treino: não use com dados reais de clientes.
