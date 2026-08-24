import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from db import get_pool, test_connection, check_table_structure


async def create_resource(table_name: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if not payload:
        raise HTTPException(status_code=400, detail="Request body is required.")

    query = f"""
        INSERT INTO {table_name} (data)
        VALUES ($1::jsonb)
        RETURNING id, data, created_at;
    """

    pool = get_pool()
    async with pool.acquire() as connection:
        row = await connection.fetchrow(query, json.dumps(payload))

    return {
        "message": f"{table_name} created successfully.",
        "record": {
            "id": row["id"],
            "data": row["data"],
            "created_at": row["created_at"].isoformat(),
        },
    }


async def get_test_db_result() -> Dict[str, str]:
    now = await test_connection()
    return {"message": "Database connection successful.", "now": now}


async def list_resources(table_name: str) -> Dict[str, List[Dict[str, Any]]]:
    query = f"""
        SELECT id, data, created_at
        FROM {table_name}
        ORDER BY id DESC;
    """

    pool = get_pool()
    async with pool.acquire() as connection:
        rows = await connection.fetch(query)

    records = []
    for row in rows:
        # Parse JSONB data if it's a string
        data = row["data"]
        if isinstance(data, str):
            data = json.loads(data)
        
        records.append({
            "id": row["id"],
            "data": data,
            "created_at": row["created_at"].isoformat(),
        })
    
    return {"records": records}


async def get_resource_by_id(table_name: str, resource_id: int) -> Dict[str, Any]:
    query = f"""
        SELECT id, data, created_at
        FROM {table_name}
        WHERE id = $1;
    """

    pool = get_pool()
    async with pool.acquire() as connection:
        row: Optional[Any] = await connection.fetchrow(query, resource_id)

    if row is None:
        raise HTTPException(status_code=404, detail=f"{table_name[:-1].title()} not found.")

    # Parse JSONB data if it's a string
    data = row["data"]
    if isinstance(data, str):
        data = json.loads(data)

    return {
        "record": {
            "id": row["id"],
            "data": data,
            "created_at": row["created_at"].isoformat(),
        }
    }


async def list_analyzed_contracts() -> Dict[str, List[Dict[str, Any]]]:
    """List all analyzed contracts from the analyzed_contracts table"""
    return await list_resources("analyzed_contracts")


async def get_analyzed_contract_by_id(contract_id: int) -> Dict[str, Any]:
    """Get a specific analyzed contract by ID"""
    return await get_resource_by_id("analyzed_contracts", contract_id)
