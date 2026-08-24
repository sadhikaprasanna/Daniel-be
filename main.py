import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from db import connect_db, disconnect_db, initialize_tables
from routes.clause_routes import router as clause_router
from routes.contract_routes import router as contract_router
from routes.debug_routes import router as debug_router
from routes.document_routes import router as document_router
from routes.report_routes import router as report_router
from routes.review_routes import router as review_router
from routes.risk_routes import router as risk_router
from routes.test_db_routes import router as test_db_router
from routes.upload_routes import router as upload_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    await connect_db()
    await initialize_tables()
    yield
    await disconnect_db()


app = FastAPI(title="CLM Backend API", lifespan=lifespan)

# Get CORS origins from environment variable, default to "*" for development
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")
allowed_origins = CORS_ORIGINS.split(",") if CORS_ORIGINS != "*" else ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Agent name prefix for all routes
AGENT_PREFIX = "/daniel-aegis"

app.include_router(contract_router, prefix=AGENT_PREFIX)
app.include_router(document_router, prefix=AGENT_PREFIX)
app.include_router(clause_router, prefix=AGENT_PREFIX)
app.include_router(risk_router, prefix=AGENT_PREFIX)
app.include_router(review_router, prefix=AGENT_PREFIX)
app.include_router(report_router, prefix=AGENT_PREFIX)
app.include_router(test_db_router, prefix=AGENT_PREFIX)
app.include_router(upload_router, prefix=AGENT_PREFIX)
app.include_router(debug_router, prefix=AGENT_PREFIX)


@app.get("/")
async def root():
    return {"message": "CLM FastAPI backend is running."}

@app.get(f"{AGENT_PREFIX}/")
async def agent_root():
    return {"message": "CLM FastAPI backend is running.", "agent": "Daniel-aegis"}
