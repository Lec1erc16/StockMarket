"""Registration and JWT login routes."""

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import current_user
from src.api.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from src.api.schemas.common import success
from src.models import User
from src.services.auth_service import AuthConflictError, AuthError, AuthService


router = APIRouter(prefix="/auth", tags=["认证"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        role=user.role.value,
        cash=user.cash,
        status=user.status.value,
    )


@router.post("/register")
def register(body: RegisterIn) -> dict:
    try:
        user = AuthService.register(body.username, body.password)
    except AuthConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success(_user_out(user).model_dump())


@router.post("/login")
def login(body: LoginIn) -> dict:
    try:
        result = AuthService.login(body.username, body.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    payload = TokenOut(
        access_token=result.token or "",
        user=_user_out(result.user),
    )
    return success(payload.model_dump())


@router.post("/logout")
def logout(_: User = Depends(current_user)) -> dict:
    return success(message="客户端应删除本地访问令牌")


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return success(_user_out(user).model_dump())
