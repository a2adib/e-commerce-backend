import os
import ssl
from collections.abc import AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession
from src.config import settings


def normalize_database_url(url: str, ca_cert: str | None = None) -> tuple[str, dict]:
    """
    Normalizes postgres:// or postgresql:// URLs for SQLAlchemy asyncpg and translates
    `sslmode` query params (such as Aiven's `?sslmode=require`) into asyncpg `connect_args`.
    """
    normalized = url
    if normalized.startswith("postgres://"):
        normalized = "postgresql+asyncpg://" + normalized[len("postgres://"):]
    elif normalized.startswith("postgresql://") and "+asyncpg" not in normalized:
        normalized = "postgresql+asyncpg://" + normalized[len("postgresql://"):]

    parsed = urlparse(normalized)
    query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))
    sslmode = query_items.pop("sslmode", None)
    clean_url = urlunparse(parsed._replace(query=urlencode(query_items)))

    connect_args: dict = {}
    if ca_cert:
        if os.path.isfile(ca_cert):
            ctx = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH, cafile=ca_cert)
        else:
            ctx = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH, cadata=ca_cert)
        connect_args["ssl"] = ctx
    elif sslmode in ("require", "verify-ca", "verify-full"):
        connect_args["ssl"] = "require"

    return clean_url, connect_args


_db_url, _connect_args = normalize_database_url(settings.DATABASE_URL, settings.DB_SSL_CA_CERT)

# Create the asynchronous engine using asyncpg (pool kept within Aiven free 20-connection limit)
engine = create_async_engine(
    _db_url,
    echo=settings.DEBUG,
    future=True,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    connect_args=_connect_args,
)

# Async session factory
async_session_factory = sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# Dependency to inject into FastAPI routes
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
