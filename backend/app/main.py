from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings
from app.services.storage import ensure_data_dirs, sync_inbox_folders


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_data_dirs()
    sync_inbox_folders()
    yield


app = FastAPI(
    title="PDF Comparison",
    description="Folder-based PDF comparison against baseline templates",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "pdf-comparison-api"}
