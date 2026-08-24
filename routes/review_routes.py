from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from controllers.resource_controller import create_resource

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.post("")
async def create_review(payload: Dict[str, Any]):
    try:
        return await create_resource("reviews", payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create reviews: {str(exc)}")
