from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from controllers.resource_controller import create_resource, get_resource_by_id, list_resources, list_analyzed_contracts, get_analyzed_contract_by_id

router = APIRouter(prefix="/contracts", tags=["contracts"])


@router.post("")
async def create_contract(payload: Dict[str, Any]):
    try:
        return await create_resource("analyzed_contracts", payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create contracts: {str(exc)}")


@router.get("")
async def list_contracts():
    try:
        return await list_analyzed_contracts()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to list contracts: {str(exc)}")


@router.get("/{contract_id}")
async def get_contract(contract_id: int):
    try:
        return await get_analyzed_contract_by_id(contract_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch contract: {str(exc)}")
