from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.session import init_database
from app.services.scheduler import start_scheme_scheduler, stop_scheme_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_database()
    start_scheme_scheduler()
    try:
        yield
    finally:
        stop_scheme_scheduler()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    description="SAMRIDDHI – National Unified Concessional Credit & Welfare Portal API (Ministry of Social Justice & Empowerment, Govt. of India)",
    lifespan=lifespan,
)

# Enable CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "title": "SAMRIDDHI – National Unified Concessional Credit & Welfare Portal API",
        "ministry": "Ministry of Social Justice and Empowerment, Govt. of India",
        "docs_url": "/docs",
        "version": settings.VERSION,
    }
