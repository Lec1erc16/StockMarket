"""CSV export routes."""

import os
import tempfile

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import FileResponse

from src.api.deps import admin_user, current_user
from src.models import User
from src.services import ExportService


router = APIRouter(tags=["导出"])


def _temp_csv() -> str:
    handle, path = tempfile.mkstemp(prefix="stockmarket_", suffix=".csv")
    os.close(handle)
    return path


def _response(path: str, filename: str, tasks: BackgroundTasks) -> FileResponse:
    tasks.add_task(os.remove, path)
    return FileResponse(path, media_type="text/csv", filename=filename)


@router.get("/export/trades")
def export_trades(
    tasks: BackgroundTasks, user: User = Depends(current_user)
) -> FileResponse:
    path = _temp_csv()
    ExportService().export_user(user.id, path)
    return _response(path, "my_trades.csv", tasks)


@router.get("/admin/export/trades")
def export_all_trades(
    tasks: BackgroundTasks, admin: User = Depends(admin_user)
) -> FileResponse:
    path = _temp_csv()
    ExportService().export_all(path, admin.id)
    return _response(path, "all_trades.csv", tasks)
