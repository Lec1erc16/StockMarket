"""Administrator-only account and configuration routes."""

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.deps import admin_user, get_db
from src.api.schemas.admin import ConfigUpdate
from src.api.schemas.common import success
from src.dao import ConfigDao, PositionDao, TradeLogDao, UserDao
from src.models import User
from src.services import AuthService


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
    conn.commit()
    return success(message="用户已注销")


@router.post("/users/{user_id}/reset")
def reset_user(
    user_id: int, _: User = Depends(admin_user), conn=Depends(get_db)
) -> dict:
    if not UserDao(conn).find_by_id(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    AuthService.reset_bankrupt(user_id)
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
    allowed_keys = {
        "init_cash",
        "bankrupt_threshold",
        "commission_rate",
        "commission_min",
        "stamp_duty",
        "daily_limit",
    }
    unknown_keys = set(body.values) - allowed_keys
    if unknown_keys:
        raise HTTPException(
            status_code=422,
            detail=f"不允许修改配置项: {', '.join(sorted(unknown_keys))}",
        )
    config = ConfigDao(conn)
    try:
        for key, value in body.values.items():
            config.set(key, value, admin.id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return success(message="配置已更新，部分参数重启后生效")
