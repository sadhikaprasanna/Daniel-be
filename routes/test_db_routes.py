from fastapi import APIRouter, HTTPException

from controllers.resource_controller import get_test_db_result

router = APIRouter(prefix="/test-db", tags=["health"])


@router.get("")
async def test_db():
    try:
        return await get_test_db_result()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Database connection failed: {str(exc)}")
