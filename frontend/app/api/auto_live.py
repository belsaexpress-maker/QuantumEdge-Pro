from fastapi import APIRouter, Depends

from app.api.auth import get_current_user
from app.models.user import User
from app.services.auto_live_bot_executor import auto_live_bot_executor

router = APIRouter(prefix="/auto-live", tags=["Automatic Live Bots"])


@router.get("/status")
def status(current_user: User = Depends(get_current_user)):
    return {
        "status": "success",
        "user_id": current_user.id,
        **auto_live_bot_executor.status(),
    }


@router.post("/sync")
def sync(current_user: User = Depends(get_current_user)):
    return {
        "status": "success",
        "user_id": current_user.id,
        **auto_live_bot_executor.synchronize(),
    }


@router.post("/cleanup-stale")
def cleanup_stale(
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        **auto_live_bot_executor.synchronize(),
    }
