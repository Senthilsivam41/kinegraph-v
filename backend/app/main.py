"""
FastAPI Application Entry Point — KineticGraph-Vectra
Includes observability layer: LangSmithTracer + MetricsCollector
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi import HTTPException, Request
from contextlib import asynccontextmanager

from backend.app.api.routes import query, ingest, health, leave
from backend.core.config import settings
from backend.services.chroma_service import ChromaService
from backend.services.neo4j_service import Neo4jService
from backend.observability.telemetry import QueryTelemetry


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle"""
    # Core services
    app.state.chroma = ChromaService()
    app.state.neo4j = Neo4jService()
    app.state.telemetry = QueryTelemetry(
        service_name=settings.APP_NAME,
        service_version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        input_cost_per_million=settings.LLM_INPUT_COST_PER_MILLION_TOKENS,
        output_cost_per_million=settings.LLM_OUTPUT_COST_PER_MILLION_TOKENS,
        otlp_endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT,
        otlp_metrics_enabled=settings.OTEL_EXPORT_METRICS_ENABLED,
    )

    yield

    # Shutdown
    try:
        app.state.neo4j.close()
    finally:
        try:
            app.state.chroma.close()
        finally:
            app.state.telemetry.shutdown()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Hybrid RAG System with Vector + Graph Databases and full observability",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.middleware("http")
async def authorize_public_api(request: Request, call_next):
    """The edge is not the sole authorization boundary for bearer API calls."""
    if settings.ENVIRONMENT == "production" and request.method != "OPTIONS" and request.url.path.startswith("/api/"):
        from backend.ingestion.auth import require_workspace

        try:
            request.state.workspace = require_workspace(request)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return await call_next(request)

# Routers
app.include_router(health.router,          prefix="/health",              tags=["Health"])
app.include_router(ingest.router,          prefix="/api/v1/ingest",       tags=["Ingestion"])
app.include_router(query.router,           prefix="/api/v1/query",        tags=["Query"])
app.include_router(leave.router,           prefix="/api/v1/leave-amendments", tags=["Leave reviews"])


@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs",
    }
