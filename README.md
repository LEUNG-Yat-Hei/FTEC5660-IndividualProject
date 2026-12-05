# FinBot

FinBot is a demo application for financial research and client-service use cases.
It combines an AI chat assistant with market-data tools and interactive charts,
and provides a separate service for summarizing research PDFs.

AI-generated information can be incomplete or incorrect and is not investment
advice. Check important figures and sources independently.

## Features

- Ask questions about companies, markets, funds, and financial data in a
  conversation. The assistant can use market data, web search, calculations, and
  Highcharts visualizations.
- Choose the general chat agent or **LLMCompiler**, which plans and executes
  tool calls and can replan when tasks fail.
- Upload one research PDF to generate a structured HTML summary.
- Revisit saved text conversations. Chart artifacts are not currently restored
  when a saved conversation is reopened.

The interface supports Simplified Chinese and English. The model selector is
currently a placeholder and does not change the backend model.

## Architecture

- `frontend/`: Next.js web application.
- `backend/`: FastAPI API, LangChain agents, financial tools, and PDF processing.
- PostgreSQL: stores users, sessions, conversations, and messages.
- `docker-compose.yml`: local PostgreSQL and optional pgAdmin services.

External model and data services require network access, credentials, and may
incur charges. Requests and uploaded documents may be sent to those providers.

## Prerequisites

- Python 3.13 or newer and [uv](https://docs.astral.sh/uv/).
- Node.js 20.9 or newer and npm.
- Docker with Compose, or an existing PostgreSQL server on `localhost:5432`.
- API credentials for DeepSeek, Google, and the configured Henjiu LLM router.
  An FMP API key is needed for Financial Modeling Prep tools.

## Setup

These commands use PowerShell and assume the project root is the current
directory. Use separate terminals for the backend and frontend.

### 1. Configure the environment

If `backend/.env` does not already exist, copy the example:

```powershell
if (-not (Test-Path backend\.env)) {
    Copy-Item backend\.env.example backend\.env
}
```

Edit `backend/.env` and replace the API key and database password placeholders.
The backend initializes the PDF agent at startup, so the DeepSeek, Google, and
router credentials must be configured even when only using chat.

For Docker Compose, create a **separate** `.env` in the project root with the
database and pgAdmin settings below. Use the same PostgreSQL values in both
files; replace the example password with your own:

```dotenv
POSTGRES_USER=finbot
POSTGRES_PASSWORD=replace_with_strong_password
POSTGRES_DB=finbot
PGADMIN_DEFAULT_EMAIL=admin@example.com
PGADMIN_DEFAULT_PASSWORD=replace_with_a_different_strong_password
```

Do not commit either `.env` file. Compose passes its root `.env` to its
containers, so keep API keys in `backend/.env`, not the root file.

Optional backend settings in the example include `CHAT_AGENT`,
`CORS_ALLOW_ORIGINS`, and `SESSION_COOKIE_SECURE`. The frontend defaults to
`http://localhost:8000`; set `NEXT_PUBLIC_API_BASE_URL` in
`frontend/.env.local` if the API uses another address.

### 2. Start PostgreSQL

From the project root:

```powershell
docker compose up -d db
```

To also start pgAdmin at `http://localhost:5050`, run
`docker compose up -d pgadmin`. PostgreSQL stores its data in a Docker volume.
Its initialization credentials apply when the volume is first created.

### 3. Start the backend

```powershell
Set-Location backend
uv sync
uv run fastapi dev main.py
```

The API runs at `http://localhost:8000`; interactive API documentation is at
`http://localhost:8000/docs`. Database tables are created at startup.

### 4. Start the frontend

In another terminal, from the project root:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. Use the same hostname for the frontend and backend
so the browser can send the session cookie.

## Using FinBot

1. Sign in with an email address.
2. Select **AI Assistant** to start a conversation. Ask a financial question or
   request a chart; toggle **LLMCompiler** in the composer to use that agent.
3. Select **Research PDF Summary** to upload one PDF and view its summary.

The login is **demo-only**: email addresses are not verified, so anyone who
enters an address can access that user's conversations. Do not use real or
sensitive data or expose this application to untrusted users. PDF uploads and
generated summaries are also written to the backend's local filesystem.

## Development

Run backend tests from `backend/`:

```powershell
uv run python -m unittest discover -s tests
```

PostgreSQL integration tests are opt-in via `FINBOT_TEST_DB=1` and require a
configured database. Run the frontend linter from `frontend/`:

```powershell
npm run lint
```

See [backend/README.md](backend/README.md) for API details and agent
configuration.
