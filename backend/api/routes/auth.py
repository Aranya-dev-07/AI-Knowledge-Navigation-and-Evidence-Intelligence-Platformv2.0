"""Authentication API routes.

This module exposes endpoints for user identity and access management,
including registration, login, token refresh, logout, and retrieval of
the currently authenticated user.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from database.schemas import (
    RefreshTokenRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> UserResponse:
    """Resolve and return the currently authenticated user from a JWT token.

    Args:
        token: Bearer access token extracted from the Authorization header.

    Returns:
        UserResponse: The authenticated user's public profile data.

    Raises:
        HTTPException: If the token is missing, invalid, expired, or the
            associated user cannot be found.
    """
    try:
        user = await auth_service.get_user_from_token(token)
    except auth_service.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
async def register(payload: UserCreate) -> UserResponse:
    """Register a new user account.

    Args:
        payload: New user registration details (e.g. email, username,
            password).

    Returns:
        UserResponse: The newly created user's public profile data.

    Raises:
        HTTPException: If a user with the given email or username already
            exists.
    """
    try:
        return await auth_service.register_user(payload)
    except auth_service.UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email or username already exists",
        ) from exc


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate a user and issue access/refresh tokens",
)
async def login(payload: UserLogin) -> TokenResponse:
    """Authenticate a user and issue JWT access and refresh tokens.

    Args:
        payload: User login credentials (email/username and password).

    Returns:
        TokenResponse: Signed access token, refresh token, and metadata.

    Raises:
        HTTPException: If the credentials are invalid or the account is
            inactive.
    """
    try:
        return await auth_service.authenticate_user(payload)
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email/username or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except auth_service.InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        ) from exc


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Exchange a valid refresh token for a new access token",
)
async def refresh_token(payload: RefreshTokenRequest) -> TokenResponse:
    """Issue a new access token using a valid refresh token.

    Args:
        payload: Contains the refresh token to be validated and exchanged.

    Returns:
        TokenResponse: A newly issued access token (and refresh token, if
            rotation is enabled).

    Raises:
        HTTPException: If the refresh token is invalid, expired, or has
            been revoked.
    """
    try:
        return await auth_service.refresh_access_token(payload.refresh_token)
    except auth_service.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user",
)
async def get_me(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> UserResponse:
    """Retrieve the profile of the currently authenticated user.

    Args:
        current_user: The authenticated user resolved from the access
            token via dependency injection.

    Returns:
        UserResponse: The authenticated user's public profile data.
    """
    return current_user


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="Log out the currently authenticated user",
)
async def logout(
    token: Annotated[str, Depends(oauth2_scheme)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> dict[str, str]:
    """Log out the current user by invalidating their active token.

    Args:
        token: Bearer access token to be revoked/blacklisted.
        current_user: The authenticated user resolved via dependency
            injection.

    Returns:
        dict[str, str]: A standardized confirmation message.

    Raises:
        HTTPException: If the token could not be invalidated.
    """
    try:
        await auth_service.revoke_token(token, user_id=current_user.id)
    except auth_service.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to process logout for the given token",
        ) from exc

    return {"status": "success", "message": "Successfully logged out"}