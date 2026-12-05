import logging
import os
from sqlalchemy.ext.asyncio import (
    create_async_engine, async_sessionmaker, AsyncConnection, AsyncSession
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy import text
from dotenv import load_dotenv
from contextlib import asynccontextmanager
from sqlalchemy.orm import sessionmaker

load_dotenv()

logger = logging.getLogger(__name__)

class DatabaseSessionManager:
    def __init__(self):
        self._engine = None
        self._session_maker = None

    async def initialize(self):
        username = os.getenv('POSTGRES_USER')
        password = os.getenv('POSTGRES_PASSWORD')
        db_name = os.getenv('POSTGRES_DB')
        host = 'localhost'
        port = '5432'

        db_url = f"postgresql+asyncpg://{username}:{password}@{host}:{port}/{db_name}"

        self._engine = create_async_engine(db_url)
        self._session_maker = async_sessionmaker(autoflush=False, autocommit=False, bind=self._engine)

        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            logger.info("Connected to database '%s' at %s:%s", db_name, host, port)
        except Exception:
            logger.exception("Failed to connect to database '%s' at %s:%s", db_name, host, port)
            raise

    async def close(self):
        if self._engine is None:
            raise Exception("DatabaseSessionManager is not initialized")
        await self._engine.dispose()
        self._engine = None
        self._session_maker = None

    @asynccontextmanager
    async def connect(self) -> AsyncConnection:
        if self._engine is None:
            raise Exception("DatabaseSessionManager is not initialized")
        async with self._engine.connect() as connection:
            try:
                yield connection
            except Exception as error:
                logger.exception(f"Connection error: {error}")
                raise
            finally:
                await connection.aclose() 

    @asynccontextmanager
    async def session(self) -> AsyncSession:
        if self._session_maker is None:
            raise Exception("DatabaseSessionManager is not initialized")
        async with self._session_maker() as session:
            try:
                yield session
            except Exception as error:
                logger.exception(f"Session error: {error}")
                raise
            finally:
                await session.aclose()

Base = declarative_base()

sessionmanager = DatabaseSessionManager()

@asynccontextmanager
async def get_db_connection():
    async with sessionmanager.connect() as connection:
        yield connection

@asynccontextmanager
async def get_db_session():
    async with sessionmanager.session() as session:
        yield session

