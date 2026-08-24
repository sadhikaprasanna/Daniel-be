from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from controllers.resource_controller import create_resource

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("")
async def create_report(payload: Dict[str, Any]):
    try:
        return await create_resource("reports", payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create reports: {str(exc)}")
