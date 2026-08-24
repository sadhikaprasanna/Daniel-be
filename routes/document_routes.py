from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from controllers.resource_controller import create_resource

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("")
async def create_document(payload: Dict[str, Any]):
    try:
        return await create_resource("documents", payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create documents: {str(exc)}")
