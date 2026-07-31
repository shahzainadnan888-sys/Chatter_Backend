"""Authentication API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.auth.dependencies import get_auth_service
from app.auth.schemas import (
    AuthUserResponse,
    ChangePasswordRequest,
    LocalOTPResponse,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    SignupStartRequest,
    TokenResponse,
)
from app.auth.services import AuthService
from app.core.dependencies import CurrentUser
from app.utils.schemas import MessageResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/signup",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an active account and sign in",
)
async def signup(
    body: SignupStartRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> LoginResponse:
    result = await service.signup(
        email=body.email,
        password=body.password,
        username=body.username,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    user = result["user"]
    return LoginResponse(
        tokens=TokenResponse(**result["tokens"]),
        user=AuthUserResponse(
            id=user.id,
            email=user.email,
            username=user.username,
            role=user.role.value,
            status=user.status.value,
            is_email_verified=user.is_email_verified,
            created_at=user.created_at,
        ),
    )


@router.post("/login", response_model=LoginResponse, summary="Login with email and password")
async def login(
    body: LoginRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> LoginResponse:
    result = await service.login(
        email=body.email,
        password=body.password,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    user = result["user"]
    return LoginResponse(
        tokens=TokenResponse(**result["tokens"]),
        user=AuthUserResponse(
            id=user.id,
            email=user.email,
            username=user.username,
            role=user.role.value,
            status=user.status.value,
            is_email_verified=user.is_email_verified,
            created_at=user.created_at,
        ),
    )


@router.post("/refresh", response_model=LoginResponse, summary="Rotate refresh token")
async def refresh(
    body: RefreshTokenRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> LoginResponse:
    result = await service.refresh(
        refresh_token=body.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    user = result["user"]
    return LoginResponse(
        tokens=TokenResponse(**result["tokens"]),
        user=AuthUserResponse(
            id=user.id,
            email=user.email,
            username=user.username,
            role=user.role.value,
            status=user.status.value,
            is_email_verified=user.is_email_verified,
            created_at=user.created_at,
        ),
    )


@router.post("/logout", response_model=MessageResponse, summary="Logout and revoke tokens")
async def logout(
    body: LogoutRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
    current_user: CurrentUser,
) -> MessageResponse:
    await service.logout(refresh_token=body.refresh_token)
    return MessageResponse(message="Logged out successfully")


@router.post(
    "/password-reset/request",
    response_model=LocalOTPResponse,
    summary="Generate a local password-reset OTP",
)
async def password_reset_request(
    body: PasswordResetRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> LocalOTPResponse:
    result = await service.request_password_reset(email=body.email)
    return LocalOTPResponse(**result)


@router.post("/password-reset/confirm", response_model=MessageResponse)
async def password_reset_confirm(
    body: PasswordResetConfirmRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> MessageResponse:
    result = await service.confirm_password_reset(
        email=body.email,
        otp=body.otp,
        new_password=body.new_password,
    )
    return MessageResponse(message=result["message"])


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> MessageResponse:
    result = await service.change_password(
        user=current_user,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return MessageResponse(message=result["message"])


@router.get("/username/check", summary="Check username availability")
async def check_username(
    service: Annotated[AuthService, Depends(get_auth_service)],
    username: str = Query(..., min_length=3, max_length=30),
) -> dict:
    return await service.check_username_available(username)


@router.get("/me", response_model=AuthUserResponse, summary="Get current authenticated user")
async def me(current_user: CurrentUser) -> AuthUserResponse:
    return AuthUserResponse(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        role=current_user.role.value,
        status=current_user.status.value,
        is_email_verified=current_user.is_email_verified,
        created_at=current_user.created_at,
    )
