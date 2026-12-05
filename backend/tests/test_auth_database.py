import os
import unittest
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import text, update
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from db import methods
from db.models import UserSession


@unittest.skipUnless(os.getenv("FINBOT_TEST_DB") == "1", "Set FINBOT_TEST_DB=1 for PostgreSQL integration tests")
class AuthDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        url = URL.create(
            "postgresql+asyncpg",
            username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host="localhost",
            port=5432,
            database=os.environ["POSTGRES_DB"],
        )
        self.engine = create_async_engine(url)
        self.addAsyncCleanup(self.engine.dispose)
        self.connection = await self.engine.connect()
        self.addAsyncCleanup(self.connection.close)
        self.transaction = await self.connection.begin()
        self.addAsyncCleanup(self.transaction.rollback)
        schema = f"finbot_test_{uuid4().hex}"
        await self.connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        await self.connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
        await self.connection.run_sync(lambda conn: methods.Base.metadata.create_all(conn, checkfirst=False))

        @asynccontextmanager
        async def test_session():
            async with AsyncSession(
                bind=self.connection, join_transaction_mode="create_savepoint"
            ) as session:
                yield session

        self.patch = patch.object(methods, "get_db_session", test_session)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    async def test_sessions_and_conversations_are_bound_to_the_same_user(self):
        user, first_session = await methods.create_user_session("user@example.com")
        same_user, second_session = await methods.create_user_session("user@example.com")
        other_user, other_session = await methods.create_user_session("other@example.com")
        self.assertEqual(user.id, same_user.id)
        self.assertNotEqual(first_session, second_session)
        self.assertEqual((await methods.get_session_user(first_session)).id, user.id)
        self.assertEqual((await methods.get_session_user(other_session)).id, other_user.id)

        conversation = await methods.create_conversation(user.id)
        await methods.create_message(conversation.id, "user", "Hello")
        self.assertEqual([item.id for item in await methods.get_conversations(user.id)], [conversation.id])
        self.assertEqual(await methods.get_conversations(other_user.id), [])
        self.assertTrue(await methods.owns_conversation(conversation.id, user.id))
        self.assertFalse(await methods.owns_conversation(conversation.id, other_user.id))
        self.assertEqual((await methods.get_messages(conversation.id))[0].content, "Hello")

        await methods.delete_user_session(first_session)
        self.assertIsNone(await methods.get_session_user(first_session))
        async with methods.get_db_session() as session:
            async with session.begin():
                await session.execute(
                    update(UserSession)
                    .where(UserSession.id == second_session)
                    .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
                )
        self.assertIsNone(await methods.get_session_user(second_session))
