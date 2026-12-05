import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from db.database_manager import Base, get_db_connection, get_db_session
from db.models import Conversations, Messages, User, UserSession

SESSION_DURATION = timedelta(days=30)


async def create_tables():
    async with get_db_connection() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.commit()


async def create_user_session(email: str) -> tuple[User, uuid.UUID]:
    async with get_db_session() as session:
        async with session.begin():
            await session.execute(
                insert(User).values(email=email).on_conflict_do_nothing(index_elements=[User.email])
            )
            user = (await session.execute(select(User).where(User.email == email))).scalar_one()
            session_id = uuid.uuid4()
            session.add(UserSession(
                id=session_id,
                user_id=user.id,
                expires_at=datetime.now(timezone.utc) + SESSION_DURATION,
            ))
        await session.refresh(user)
        return user, session_id


async def get_session_user(session_id: uuid.UUID) -> User | None:
    async with get_db_session() as session:
        result = await session.execute(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(UserSession.id == session_id, UserSession.expires_at > datetime.now(timezone.utc))
        )
        return result.scalar_one_or_none()


async def delete_user_session(session_id: uuid.UUID) -> None:
    async with get_db_session() as session:
        async with session.begin():
            await session.execute(delete(UserSession).where(UserSession.id == session_id))


async def get_conversations(user_id: uuid.UUID):
    async with get_db_session() as session:
        result = await session.execute(
            select(Conversations)
            .where(Conversations.user_id == user_id)
            .order_by(Conversations.updated_at.desc())
        )
        return result.scalars().all()


async def owns_conversation(conversation_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    async with get_db_session() as session:
        result = await session.execute(
            select(Conversations.id).where(
                Conversations.id == conversation_id, Conversations.user_id == user_id
            )
        )
        return result.scalar_one_or_none() is not None


async def get_messages(conversation_id: uuid.UUID):
    async with get_db_session() as session:
        result = await session.execute(
            select(Messages)
            .where(Messages.conversation_id == conversation_id)
            .order_by(Messages.created_at.asc(), Messages.id.asc())
        )
        return result.scalars().all()


async def create_conversation(user_id: uuid.UUID):
    async with get_db_session() as session:
        async with session.begin():
            conversation = Conversations(user_id=user_id, title="新对话")
            session.add(conversation)
        await session.refresh(conversation)
        return conversation


async def create_message(conversation_id: uuid.UUID, role: str, content: str):
    async with get_db_session() as session:
        async with session.begin():
            message = Messages(conversation_id=conversation_id, role=role, content=content)
            session.add(message)
            await session.execute(
                update(Conversations)
                .where(Conversations.id == conversation_id)
                .values(updated_at=datetime.now(timezone.utc))
            )
        return message
