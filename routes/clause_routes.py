from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from controllers.resource_controller import create_resource

router = APIRouter(prefix="/clauses", tags=["clauses"])


@router.post("")
async def create_clause(payload: Dict[str, Any]):
    try:
        return await create_resource("clauses", payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create clauses: {str(exc)}")
