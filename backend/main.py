from datetime import datetime
import os
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr
from typing import Any, AsyncIterator, Literal, Protocol
from contextlib import asynccontextmanager
from db.methods import (
    SESSION_DURATION, create_conversation, create_message, create_tables,
    create_user_session, delete_user_session, get_conversations, get_messages,
    get_session_user, owns_conversation,
)
from db.models import User
from logging import getLogger
from uuid import UUID
from pathlib import Path
import json
import asyncio

ChatMethod = Literal["general", "llm_compiler"]


class ChatAgent(Protocol):
    def arun(self, user_query: str, history: list[dict[str, str]] | None = None) -> AsyncIterator[dict[str, Any]]: ...


def create_chat_agent(method: ChatMethod) -> ChatAgent:
    if method == "general":
        from agent.general_agent import GeneralAgent
        return GeneralAgent()
    from agent.llm_compiler.chain_compiler import LLMCompiler
    return LLMCompiler.from_environment()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.database_manager import sessionmanager
    await sessionmanager.initialize()
    await create_tables()

    from core.logging_config import configure_logging
    configure_logging()

    from agent.pdf_agent import PDFAgent
    agent_type = os.getenv("CHAT_AGENT", "general").strip().lower()
    if agent_type not in ("general", "llm_compiler"):
        raise ValueError(f"Unsupported CHAT_AGENT: {agent_type!r}. Use 'general' or 'llm_compiler'.")
    app.state.default_chat_method = agent_type
    app.state.chat_agents = {agent_type: create_chat_agent(agent_type)}
    app.state.chat_agents_lock = asyncio.Lock()
    app.state.pdf_agent = PDFAgent()

    yield
    await sessionmanager.close()

logger = getLogger(__name__)
app = FastAPI(lifespan=lifespan)
app.mount(
    "/api/charts",
    StaticFiles(directory=Path(__file__).resolve().parent / "agent" / "charts", check_dir=False),
    name="charts",
)
allowed_origins = [origin.strip() for origin in os.getenv(
    "CORS_ALLOW_ORIGINS", "http://localhost:3000"
).split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def check_request_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in allowed_origins:
        return JSONResponse(status_code=403, content={"detail": "Origin not allowed."})
    return await call_next(request)


SESSION_COOKIE = "finbot_session"


class LoginRequest(BaseModel):
    email: EmailStr


class UserResponse(BaseModel):
    id: UUID
    email: str


async def current_user(finbot_session: str | None = Cookie(default=None)) -> User:
    try:
        session_id = UUID(finbot_session) if finbot_session else None
    except ValueError:
        session_id = None
    user = await get_session_user(session_id) if session_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return user


@app.post("/api/auth/login", response_model=UserResponse)
async def login(data: LoginRequest, response: Response):
    user, session_id = await create_user_session(str(data.email).strip().lower())
    response.set_cookie(
        key=SESSION_COOKIE,
        value=str(session_id),
        max_age=int(SESSION_DURATION.total_seconds()),
        httponly=True,
        secure=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
        samesite="lax",
        path="/",
    )
    return UserResponse(id=user.id, email=user.email)


@app.get("/api/auth/me", response_model=UserResponse)
async def get_current_user(user: User = Depends(current_user)):
    return UserResponse(id=user.id, email=user.email)


@app.post("/api/auth/logout", status_code=204)
async def logout(response: Response, finbot_session: str | None = Cookie(default=None)):
    try:
        session_id = UUID(finbot_session) if finbot_session else None
    except ValueError:
        session_id = None
    if session_id:
        await delete_user_session(session_id)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")


class ConversationResponse(BaseModel):
    id: str
    title: str
    updated_at: datetime


class ChatConfigResponse(BaseModel):
    default_method: ChatMethod


@app.get("/api/chat/config", response_model=ChatConfigResponse, dependencies=[Depends(current_user)])
async def chat_config(request: Request):
    return ChatConfigResponse(default_method=request.app.state.default_chat_method)


async def get_chat_agent(request: Request, method: ChatMethod | None) -> ChatAgent:
    selected_method = method or request.app.state.default_chat_method
    async with request.app.state.chat_agents_lock:
        if selected_method not in request.app.state.chat_agents:
            try:
                request.app.state.chat_agents[selected_method] = create_chat_agent(selected_method)
            except Exception as error:
                logger.exception("Unable to initialize chat method %s.", selected_method)
                raise HTTPException(
                    status_code=503,
                    detail="The selected chat method is unavailable. Check backend configuration.",
                ) from error
        return request.app.state.chat_agents[selected_method]


@app.get("/api/conversations", response_model=list[ConversationResponse])
async def list_conversations(user: User = Depends(current_user)):
    conversations = await get_conversations(user_id=user.id)
    return [ConversationResponse(
        id=str(conversation.id),
        title=conversation.title,
        updated_at=conversation.updated_at
    ) for conversation in conversations]

class MessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime

async def require_conversation(conversation_id: UUID, user: User):
    if not await owns_conversation(conversation_id, user.id):
        raise HTTPException(status_code=404, detail="Conversation not found.")


@app.get("/api/{conversation_id}", response_model=list[MessageResponse])
async def get_conversation_messages(conversation_id: UUID, user: User = Depends(current_user)):
    await require_conversation(conversation_id, user)
    messages = await get_messages(conversation_id=conversation_id)
    return [
        MessageResponse(
            id=str(message.id),
            role=message.role,
            content=message.content,
            created_at=message.created_at,
        ) for message in messages
    ]


async def stream_chat(agent: ChatAgent, conversation_id: UUID, query: str, history: list[dict[str, str]]):
    await create_message(conversation_id=conversation_id, role="user", content=query)

    async def event_stream():
        try:
            yield f"data: {json.dumps({'type': 'conversation', 'conversation_id': str(conversation_id)})}\n\n"
            async for event in agent.arun(query, history):
                if event["type"] == "complete":
                    await create_message(conversation_id=conversation_id, role="assistant", content=event["response"])
                yield f"data: {json.dumps(event)}\n\n"
        except asyncio.CancelledError:
            logger.info("Chat stream cancelled for conversation %s.", conversation_id)
            raise
        except Exception:
            logger.exception("Chat agent processing failed")
            yield f"data: {json.dumps({'type': 'error', 'message': 'Chat agent processing failed'})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/messages", status_code=202)
async def create_chat(
    request: Request,
    query: str = Form(default=""),
    model: str = Form(...),
    method: ChatMethod | None = Form(default=None),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(current_user),
) -> StreamingResponse:
    
    normalized_query = query.strip()
    normalized_model = model.strip()
    if not normalized_query and not files:
        raise HTTPException(status_code=422, detail="Provide a query or at least one file.")
    if not normalized_model:
        raise HTTPException(status_code=422, detail="A model is required.")

    agent = await get_chat_agent(request, method)
    conversation = await create_conversation(user_id=user.id)
    return await stream_chat(agent, conversation.id, normalized_query, [])

@app.post("/api/{conversation_id}/messages", status_code=202)
async def query_chat(
    conversation_id: UUID,
    request: Request,
    query: str = Form(default=""),
    model: str = Form(...),
    method: ChatMethod | None = Form(default=None),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(current_user),
) -> StreamingResponse:
    normalized_query = query.strip()
    normalized_model = model.strip()
    if not normalized_query and not files:
        raise HTTPException(status_code=422, detail="Provide a query or at least one file.")
    if not normalized_model:
        raise HTTPException(status_code=422, detail="A model is required.")

    await require_conversation(conversation_id, user)
    agent = await get_chat_agent(request, method)
    messages = await get_messages(conversation_id)
    history = [{"role": message.role, "content": message.content} for message in messages]
    return await stream_chat(agent, conversation_id, normalized_query, history)

async def load_files(files: list[UploadFile], path: Path) -> list[Path]:
    path.mkdir(parents=True, exist_ok=True)
    saved_files: list[Path] = []

    for file in files:
        filename = Path(file.filename or "").name
        if not filename:
            raise HTTPException(status_code=422, detail="Uploaded files must include a filename.")

        destination = path / filename
        try:
            with destination.open("wb") as output:
                while chunk := await file.read(1024 * 1024):
                    output.write(chunk)
        except OSError as error:
            logger.exception("Unable to save uploaded file %s.", filename)
            raise HTTPException(status_code=500, detail=f"Unable to save uploaded file: {filename}") from error
        finally:
            await file.close()

        saved_files.append(destination)

    return saved_files

@app.post("/api/services/pdf-summary", dependencies=[Depends(current_user)])
async def summarize_research_pdf(file: UploadFile = File(...)) -> StreamingResponse:
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=422, detail="Only PDF files are supported.")

    saved_files = await load_files([file], Path("uploads"))
    pdf_agent = app.state.pdf_agent

    async def event_stream():
        try:
            async for event in pdf_agent.arun(saved_files[0]):
                if event["type"] == "tool_call":
                    yield f"data: {json.dumps(event)}\n\n"
                elif event["type"] == "complete":
                    yield f"data: {json.dumps(event)}\n\n"
        except Exception as error:
            root_error = getattr(error, "orig", error)
            logger.exception("Research PDF summarization failed: %s", root_error)
            yield f"data: {json.dumps({'type': 'error', 'message': 'PDF agent processing failed'})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
