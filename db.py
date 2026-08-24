import os
import ssl
from pathlib import Path
from typing import Optional
import re

import asyncpg
from dotenv import load_dotenv

# -------------------------------
# Load .env (both locations)
# -------------------------------
BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env", override=False)

# -------------------------------
# DEFAULT FALLBACK VALUES
# -------------------------------
DEFAULT_DATABASE_URL = "postgresql://neondb_owner:npg_PCAbzJ12YclQ@ep-round-tree-a400w3tm-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
DEFAULT_DB_SCHEMA = "Daniel"
DB_CON_STR="dbname=aegis user=L00pqauser password='DL#%_$3,hd*!YGBv' host=t-aegis-dev-psql.postgres.database.azure.com port=5432"
# -------------------------------
# ENV VARIABLES (with fallback)
# -------------------------------
DATABASE_URL = os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
DB_CON_STR = os.getenv("DB_CON_STR")  # optional
DB_SCHEMA = os.getenv("DB_SCHEMA") or DEFAULT_DB_SCHEMA

TABLES = ("contracts", "documents", "clauses", "risk", "reviews", "reports")
ANALYZED_CONTRACTS_TABLE = "analyzed_contracts"

_pool: Optional[asyncpg.Pool] = None


# -------------------------------
# Parse key-value connection string
# -------------------------------
def _parse_connection_string(conn_str: str) -> dict:
    pattern = r'(\w+)=([^\s]+(?:\s+(?!\w+=)[^\s]+)*)'
    matches = re.findall(pattern, conn_str)

    params = {}
    for key, value in matches:
        value = value.strip('"').strip("'")
        params[key] = value

    return params


# -------------------------------
# Build PostgreSQL URL
# -------------------------------
def _build_database_url(params: dict) -> str:
    from urllib.parse import quote_plus

    user = params.get("user", "postgres")
    password = params.get("password", "")
    host = params.get("host", "localhost")
    port = params.get("port", "5432")
    dbname = params.get("dbname", "postgres")

    password_encoded = quote_plus(password) if password else ""

    if password_encoded:
        return f"postgresql://{user}:{password_encoded}@{host}:{port}/{dbname}"
    else:
        return f"postgresql://{user}@{host}:{port}/{dbname}"


# -------------------------------
# SSL context
# -------------------------------
def _build_ssl_context() -> ssl.SSLContext:
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    return ssl_context


# -------------------------------
# Connect DB
# -------------------------------
async def connect_db() -> None:
    global _pool
    global DB_SCHEMA

    connection_string = None

    if DB_CON_STR:
        params = _parse_connection_string(DB_CON_STR)

        if "db_schema" in params:
            DB_SCHEMA = params["db_schema"]

        connection_string = _build_database_url(params)

    elif DATABASE_URL:
        connection_string = DATABASE_URL

    else:
        raise RuntimeError("No database configuration found.")

    _pool = await asyncpg.create_pool(
        dsn=connection_string,
        ssl=_build_ssl_context(),
        min_size=1,
        max_size=10,
        server_settings={"search_path": DB_SCHEMA},
    )


# -------------------------------
# Disconnect DB
# -------------------------------
async def disconnect_db() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


# -------------------------------
# Get pool
# -------------------------------
def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database not connected.")
    return _pool


# -------------------------------
# Initialize tables
# -------------------------------
async def initialize_tables() -> None:
    pool = get_pool()

    async with pool.acquire() as connection:
        await connection.execute(f"CREATE SCHEMA IF NOT EXISTS {DB_SCHEMA};")
        await connection.execute(f"SET search_path TO {DB_SCHEMA};")

        for table_name in TABLES:
            await connection.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {DB_SCHEMA}.{table_name} (
                    id BIGSERIAL PRIMARY KEY,
                    data JSONB NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )

        await connection.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {DB_SCHEMA}.{ANALYZED_CONTRACTS_TABLE} (
                id BIGSERIAL PRIMARY KEY,
                data JSONB NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
            """
        )


# -------------------------------
# Test connection
# -------------------------------
async def test_connection() -> str:
    pool = get_pool()

    async with pool.acquire() as connection:
        await connection.execute(f"SET search_path TO {DB_SCHEMA};")
        row = await connection.fetchrow("SELECT NOW() AS now;")

    return str(row["now"])


# -------------------------------
# Check table structure
# -------------------------------
async def check_table_structure(table_name: str) -> dict:
    pool = get_pool()

    async with pool.acquire() as connection:
        await connection.execute(f"SET search_path TO {DB_SCHEMA};")

        exists = await connection.fetchval(
            """
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_schema = $1 AND table_name = $2
            );
            """,
            DB_SCHEMA,
            table_name,
        )

        if not exists:
            return {"exists": False, "columns": []}

        columns = await connection.fetch(
            """
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_schema = $1 AND table_name = $2
            ORDER BY ordinal_position;
            """,
            DB_SCHEMA,
            table_name,
        )

        return {
            "exists": True,
            "columns": [
                {"name": col["column_name"], "type": col["data_type"]}
                for col in columns
            ],
        }