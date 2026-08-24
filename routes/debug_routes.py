from fastapi import APIRouter, HTTPException

from db import check_table_structure

router = APIRouter(prefix="/debug", tags=["debug"])


@router.get("/table/{table_name}")
async def get_table_structure(table_name: str):
    """Get the structure of a database table"""
    try:
        structure = await check_table_structure(table_name)
        return structure
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to check table: {str(exc)}")
