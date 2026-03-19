"""
System maintenance router.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from services.system_service import get_runtime_info, initialize_system
from utils.auth import verify_token

router = APIRouter()


class ResetSystemRequest(BaseModel):
    clean_artifacts: bool = True


class ResetSystemResponse(BaseModel):
    message: str
    clean_artifacts: bool
    inventory_seeded: int
    uploads_removed: int
    results_removed: int


@router.get("/runtime")
async def get_system_runtime(_: str = Depends(verify_token)):
    return get_runtime_info()


@router.post("/reset", response_model=ResetSystemResponse)
async def reset_system(
    payload: ResetSystemRequest,
    _: str = Depends(verify_token),
):
    try:
        result = initialize_system(
            reset=True,
            clean_artifacts=payload.clean_artifacts,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return ResetSystemResponse(
        message="系统已恢复到初始状态",
        clean_artifacts=result["clean_artifacts"],
        inventory_seeded=result["inventory_seeded"],
        uploads_removed=result["uploads_removed"],
        results_removed=result["results_removed"],
    )
