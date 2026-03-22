"""FastAPI main application."""

import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.database.connection import init_db
from app.config import get_settings
from app.api import (
    games_router,
    odds_router,
    props_router,
    parlays_router,
    analysis_router,
    system_router,
)

# Configure logging
settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info("🚀 Starting Parlay Builder AI...")
    logger.info(f"Log level: {settings.log_level}")
    logger.info(f"LLM provider: {settings.llm_provider}")
    logger.info(f"Database: {settings.database_url}")
    
    await init_db()
    logger.info("✅ Database initialized")
    
    yield
    
    # Shutdown
    logger.info("👋 Shutting down...")


app = FastAPI(
    title="Parlay Builder AI",
    description="AI-powered sports betting parlay builder with SGP analysis",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all incoming requests and responses."""
    start_time = time.time()
    
    # Log request
    logger.info(f"→ {request.method} {request.url.path}")
    if request.query_params:
        logger.debug(f"  Query params: {dict(request.query_params)}")
    
    try:
        response = await call_next(request)
        
        # Calculate request duration
        duration = (time.time() - start_time) * 1000
        
        # Log response
        status_emoji = "✅" if response.status_code < 400 else "❌"
        logger.info(f"{status_emoji} {request.method} {request.url.path} - {response.status_code} ({duration:.0f}ms)")
        
        return response
    except Exception as e:
        duration = (time.time() - start_time) * 1000
        logger.error(f"❌ {request.method} {request.url.path} - ERROR ({duration:.0f}ms): {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "error": str(e)}
        )

# Register routers
app.include_router(games_router)
app.include_router(odds_router)
app.include_router(props_router)
app.include_router(parlays_router)
app.include_router(analysis_router)
app.include_router(system_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Parlay Builder AI",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "running",
    }
