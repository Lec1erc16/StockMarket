"""Administrator-only account and configuration routes."""

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.deps import admin_user, get_db
from src.api.schemas.admin import ConfigUpdate
from src.api.schemas.common import success
from src.dao import ConfigDao, PositionDao, TradeLogDao, UserDao
from src.models import User
from src.services import AuthService
from src.services.auth_service import AuthConflictError, AuthNotFoundError


router = APIRouter(prefix="/admin", tags=["管理员"])


@router.get("/users")
def users(_: User = Depends(admin_user), conn=Depends(get_db)) -> dict:
    return success([
        {
            "id": user.id,
            "username": user.username,
            "role": user.role.value,
            "cash": user.cash,
            "status": user.status.value,
            "margin_enabled": user.margin_enabled,
        }
        for user in UserDao(conn).list_all()
    ])


@router.get("/users/{user_id}/positions")
def user_positions(
    user_id: int, _: User = Depends(admin_user), conn=Depends(get_db)
) -> dict:
    if not UserDao(conn).find_by_id(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    return success([
        {
            "stock_id": p.stock_id,
            "qty": p.qty,
            "avg_cost": p.avg_cost,
            "position_type": p.position_type.value,
        }
        for p in PositionDao(conn).list_by_user(user_id)
    ])


@router.get("/trades")
def trades(
    limit: int = Query(500, ge=1, le=5000),
    _: User = Depends(admin_user),
    conn=Depends(get_db),
) -> dict:
    return success([vars(row) for row in TradeLogDao(conn).list_all(limit)])


@router.delete("/users/{user_id}")
def disable_user(
    user_id: int, admin: User = Depends(admin_user), conn=Depends(get_db)
) -> dict:
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="不能注销当前管理员账户")
    if not UserDao(conn).find_by_id(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    UserDao(conn).soft_delete(user_id)
    return success(message="用户已注销")


@router.post("/users/{user_id}/reset")
def reset_user(
    user_id: int, _: User = Depends(admin_user), conn=Depends(get_db)
) -> dict:
    try:
        AuthService.reset_bankrupt(conn, user_id)
    except AuthNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AuthConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return success(message="账户已重置")


@router.get("/config")
def get_config(_: User = Depends(admin_user), conn=Depends(get_db)) -> dict:
    return success(ConfigDao(conn).all())


@router.put("/config")
def update_config(
    body: ConfigUpdate,
    admin: User = Depends(admin_user),
    conn=Depends(get_db),
) -> dict:
    config = ConfigDao(conn)
    for key, value in body.values.items():
        config.set(key, value, admin.id)
    return success(message="配置已更新，部分参数重启后生效")
