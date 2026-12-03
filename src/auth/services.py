from datetime import datetime, timedelta, timezone
import secrets
from typing import Optional
import httpx
import jwt
from pwdlib import PasswordHash
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import settings
from src.common.exceptions import http_400, http_401, http_403
from src.common.queries import create_instance
from src.common.redis import get_redis_client
from src.auth.models import User, UserRole

# Recommended modern password hasher using pwdlib
password_hash_helper = PasswordHash.recommended()

# In-memory token blacklist fallback when Redis isn't running
_blacklisted_tokens: set[str] = set()


def hash_password(password: str) -> str:
    return password_hash_helper.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return password_hash_helper.verify(plain, hashed)


def create_access_token(public_id: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": public_id,
        "role": role,
        "exp": expire,
        "type": "access",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(public_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload = {
        "sub": public_id,
        "exp": expire,
        "type": "refresh",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        return payload
    except jwt.PyJWTError:
        raise http_401("Invalid or expired token", code="INVALID_TOKEN")


async def blacklist_token(token: str):
    try:
        payload = decode_token(token)
        exp = payload.get("exp")
        ttl = max(0, int(exp - datetime.now(timezone.utc).timestamp())) if exp else 3600
        redis = await get_redis_client()
        if redis:
            await redis.setex(f"blacklist:{token}", ttl, "1")
        else:
            _blacklisted_tokens.add(token)
    except Exception:
        _blacklisted_tokens.add(token)


async def is_token_blacklisted(token: str) -> bool:
    redis = await get_redis_client()
    if redis:
        try:
            return bool(await redis.exists(f"blacklist:{token}"))
        except Exception:
            pass
    return token in _blacklisted_tokens


async def register_customer(
    session: AsyncSession, name: str, email: str, password: str, phone: Optional[str] = None
) -> User:
    existing = await session.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise http_400("Email already registered", code="EMAIL_ALREADY_EXISTS")

    user = await create_instance(
        session,
        User,
        name=name,
        email=email,
        phone=phone,
        password_hash=hash_password(password),
        role=UserRole.CUSTOMER,
    )
    return user


async def create_admin(
    session: AsyncSession, name: str, email: str, password: str, setup_key: str, phone: Optional[str] = None
) -> User:
    if setup_key != settings.ADMIN_SETUP_KEY:
        raise http_403("Invalid setup key", code="INVALID_SETUP_KEY")

    existing = await session.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise http_400("Email already registered", code="EMAIL_ALREADY_EXISTS")

    user = await create_instance(
        session,
        User,
        name=name,
        email=email,
        phone=phone,
        password_hash=hash_password(password),
        role=UserRole.ADMIN,
    )
    return user


async def authenticate_user(
    session: AsyncSession, email: str, password: str
) -> User:
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        raise http_401("Invalid email or password", code="INVALID_CREDENTIALS")
    if not user.is_active:
        raise http_401("Account is deactivated", code="ACCOUNT_DEACTIVATED")
    return user


async def refresh_user_tokens(
    session: AsyncSession, refresh_token: str
) -> tuple[str, str]:
    if await is_token_blacklisted(refresh_token):
        raise http_401("Token has been revoked", code="TOKEN_REVOKED")

    payload = decode_token(refresh_token)
    if payload.get("type") != "refresh":
        raise http_401("Invalid token type", code="INVALID_TOKEN_TYPE")

    public_id = payload.get("sub")
    result = await session.execute(
        select(User).where(User.public_id == public_id)
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise http_401("User not found or inactive", code="USER_INACTIVE")

    # Blacklist old refresh token to enforce refresh token rotation
    await blacklist_token(refresh_token)

    role_str = user.role.value if hasattr(user.role, "value") else str(user.role)
    new_access = create_access_token(user.public_id, role_str)
    new_refresh = create_refresh_token(user.public_id)
    return new_access, new_refresh


async def verify_google_id_token(id_token: str) -> dict:
    """Verify a Google OAuth2 ID token via Google's tokeninfo endpoint."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": id_token},
        )
    if resp.status_code != 200:
        raise http_401("Invalid Google ID token", code="INVALID_GOOGLE_TOKEN")

    claims = resp.json()
    email = claims.get("email")
    google_sub = claims.get("sub")
    if not email or not google_sub:
        raise http_401("Google token missing email or subject", code="INVALID_GOOGLE_TOKEN")
    return claims


async def authenticate_google_user(session: AsyncSession, id_token: str) -> User:
    claims = await verify_google_id_token(id_token)
    email = str(claims["email"]).lower()
    google_sub = str(claims["sub"])
    name = claims.get("name") or email.split("@")[0]
    avatar_url = claims.get("picture")

    stmt = select(User).where(User.google_id == google_sub)
    user = (await session.execute(stmt)).scalar_one_or_none()
    if not user:
        user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user:
            user.google_id = google_sub
            if avatar_url and not user.avatar_url:
                user.avatar_url = avatar_url
            session.add(user)
            await session.commit()
            await session.refresh(user)

    if not user:
        user = await create_instance(
            session,
            User,
            name=name,
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role=UserRole.CUSTOMER,
            google_id=google_sub,
            avatar_url=avatar_url,
        )

    if not user.is_active:
        raise http_401("Account is deactivated", code="ACCOUNT_DEACTIVATED")
    return user
