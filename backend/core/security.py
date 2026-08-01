"""Authentication and security utilities.

Provides password hashing/verification, JWT access and refresh token
creation and validation, OAuth2 bearer authentication wiring, and a
low-level dependency for resolving the decoded token payload of the
current request.
"""

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import ExpiredSignatureError, JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ValidationError

from core.config import settings

# ----------------------------------------------------------------------
# Password hashing
# ----------------------------------------------------------------------

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt.

    Args:
        password: The plaintext password to hash.

    Returns:
        str: The resulting bcrypt password hash.
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash.

    Args:
        plain_password: The plaintext password supplied by the user.
        hashed_password: The stored bcrypt hash to compare against.

    Returns:
        bool: ``True`` if the password matches the hash, ``False``
            otherwise.
    """
    return pwd_context.verify(plain_password, hashed_password)


# ----------------------------------------------------------------------
# Token payload model
# ----------------------------------------------------------------------


class TokenType(StrEnum):
    """Enumerates the supported JWT token types."""

    ACCESS = "access"
    REFRESH = "refresh"


class TokenPayload(BaseModel):
    """Represents the decoded claims of a TrustLens JWT.

    Attributes:
        sub: Subject of the token — typically the user's unique
            identifier.
        exp: Expiration time, in seconds since the Unix epoch.
        iat: Issued-at time, in seconds since the Unix epoch.
        iss: Token issuer.
        type: The token's type (access or refresh).
    """

    sub: str
    exp: int
    iat: int
    iss: str
    type: TokenType


# ----------------------------------------------------------------------
# Token creation
# ----------------------------------------------------------------------


def _create_token(subject: str, token_type: TokenType, expires_delta: timedelta) -> str:
    """Build and sign a JWT for the given subject and token type.

    Args:
        subject: The token subject, typically a user ID.
        token_type: Whether this is an access or refresh token.
        expires_delta: How long the token should remain valid.

    Returns:
        str: The encoded, signed JWT.
    """
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "iss": settings.TOKEN_ISSUER,
        "type": token_type.value,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT access token.

    Args:
        subject: The token subject, typically a user ID.
        expires_delta: Optional custom expiration window. Defaults to
            ``settings.ACCESS_TOKEN_EXPIRE_MINUTES``.

    Returns:
        str: The encoded, signed access token.
    """
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return _create_token(subject, TokenType.ACCESS, delta)


def create_refresh_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT refresh token.

    Args:
        subject: The token subject, typically a user ID.
        expires_delta: Optional custom expiration window. Defaults to
            ``settings.REFRESH_TOKEN_EXPIRE_DAYS``.

    Returns:
        str: The encoded, signed refresh token.
    """
    delta = expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return _create_token(subject, TokenType.REFRESH, delta)


# ----------------------------------------------------------------------
# Token validation
# ----------------------------------------------------------------------


class TokenError(Exception):
    """Raised when a JWT cannot be decoded or fails validation."""


def decode_token(token: str, expected_type: TokenType | None = None) -> TokenPayload:
    """Decode and validate a JWT, returning its structured payload.

    Args:
        token: The encoded JWT to decode.
        expected_type: If provided, the token's ``type`` claim must
            match this value.

    Returns:
        TokenPayload: The validated, structured token claims.

    Raises:
        TokenError: If the token is expired, malformed, has an invalid
            signature, fails schema validation, or does not match the
            expected token type.
    """
    try:
        raw_payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            issuer=settings.TOKEN_ISSUER,
        )
    except ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except JWTError as exc:
        raise TokenError("Token is invalid") from exc

    try:
        payload = TokenPayload(**raw_payload)
    except ValidationError as exc:
        raise TokenError("Token payload is malformed") from exc

    if expected_type is not None and payload.type != expected_type:
        raise TokenError(f"Expected a {expected_type.value} token")

    return payload


# ----------------------------------------------------------------------
# OAuth2 bearer authentication
# ----------------------------------------------------------------------

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")

credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_token_payload(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> TokenPayload:
    """Resolve and validate the decoded access-token payload for a
    request.

    This is a low-level dependency intended for use by service-layer
    code (e.g. ``auth_service``) that needs the raw token subject and
    claims, as distinct from the full user profile.

    Args:
        token: Bearer access token extracted from the Authorization
            header.

    Returns:
        TokenPayload: The validated payload of the access token.

    Raises:
        HTTPException: If the token is missing, malformed, expired, or
            is not a valid access token.
    """
    try:
        return decode_token(token, expected_type=TokenType.ACCESS)
    except TokenError as exc:
        raise credentials_exception from exc