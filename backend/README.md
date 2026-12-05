# APIs

## Environment setup

Use `.env.example` as a template for `backend/.env`, replacing the placeholders
with your own credentials. Do not overwrite an existing `.env` or commit secrets.
Docker Compose reads a separate `.env` in the project root: set its PostgreSQL
values to match `backend/.env` and configure the pgAdmin values there.

The frontend defaults to `http://localhost:8000`. If needed, set
`NEXT_PUBLIC_API_BASE_URL` in the frontend's `.env.local`.

## Demo sign-in

The login page accepts an email address and creates a user on first sign-in. Existing
users sign in with the same email. `POST /api/auth/login` accepts `{"email":"..."}` and
sets an HttpOnly, SameSite=Lax UUID session cookie for 30 days. `GET /api/auth/me`
returns the current user, and `POST /api/auth/logout` revokes the session and clears
the cookie. Users, sessions, and conversations are stored in PostgreSQL; new tables
are created when the backend starts.

**This is demo-only identification, not secure authentication.** Emails are not
verified, so anyone can sign in as any user by entering their email and see that
user's conversations. Do not use real or sensitive data or expose this to untrusted
users. Add email verification or another authentication mechanism before production.

Conversation and PDF endpoints require the session cookie. Conversation endpoints
return only the signed-in user's conversations; another user's conversation ID returns
404. Frontend requests must include credentials. Use the same hostname (for example
`localhost`) for the frontend and backend so the browser sends the cookie.

For HTTPS, set `SESSION_COOKIE_SECURE=true` in the backend environment. Set
`CORS_ALLOW_ORIGINS` to the exact comma-separated frontend origins; credentialed
requests and state-changing requests are restricted to those browser origins.

## Chat queries

The frontend sends chat queries as `multipart/form-data`.

| Endpoint | Use |
| --- | --- |
| `POST /api/messages` | Creates a conversation from its first message. |
| `POST /api/{conversation_id}/messages` | Adds a message to an existing conversation. |
| `GET /api/conversations` | Lists conversations ordered by `updated_at`. |
| `GET /api/{conversation_id}` | Returns the messages for a conversation. |
| `GET /api/chat/config` | Returns the default chat method for the frontend. |

Both chat POST endpoints accept these fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `query` | string | No, if `files` is supplied | User's chat message. |
| `model` | string | Yes | Selected model identifier. |
| `method` | `general` or `llm_compiler` | No | Agent for this message; defaults to `CHAT_AGENT` when omitted. |
| `files` | file[] | No, if `query` is supplied | One or more uploaded files. |

Both POST endpoints stream agent events as `text/event-stream`. The completed
assistant response is saved to the conversation and prior messages are passed to
the agent on subsequent requests.

### Selecting the chat agent

Use the **LLMCompiler** switch beside the chat composer to choose the method for
each message, including within an existing conversation. The choice affects only
the current browser page and resets to the backend default on reload.

The general agent is the default. Set `CHAT_AGENT=llm_compiler` in the backend
environment (or in `backend/.env`) and restart the backend to change the initial
default; `CHAT_AGENT=general` restores it. The other agent is initialized when first
selected. If its required configuration is missing, the request returns an error
instead of switching to a different agent.

LLMCompiler uses `DEEPSEEK_API_KEY` and the `deepseek-chat` model for planning,
joining, and generating the answer. It executes independent tool calls concurrently,
passes results to dependent tasks, and can replan twice before answering with the
available observations. Invalid plans are retried up to three times per planning
round; if they remain invalid, the failure is included in the observations rather
than executing a partial plan. Chart configurations must be valid JSON; failed
chart calls can be corrected during replanning. The same tool credentials used by the general agent are
required for any services selected by the planner. The frontend model selector is
not currently used to select the underlying model.

Chart series must contain arrays of Highcharts points, not complete tool-response
objects. Invalid series data is reported as a failed chart task so the compiler can
extract the values and retry rather than display an empty chart.

## Research PDF summary

`POST /api/services/pdf-summary` accepts exactly one PDF as `multipart/form-data`.

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `file` | PDF file | Yes | Research paper to summarize. |

The endpoint streams agent events as `text/event-stream`; its completion event
contains the generated HTML, which the frontend displays in a sandboxed iframe.

Set `NEXT_PUBLIC_API_BASE_URL` in the frontend environment when the API is not available at
`http://localhost:8000`. Set `CORS_ALLOW_ORIGINS` in the backend to a comma-separated list of permitted
frontend origins; it defaults to `http://localhost:3000`.