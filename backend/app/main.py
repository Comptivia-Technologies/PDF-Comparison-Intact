import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings
from app.core.database import close_db, connect_db, get_db
from app.services.audit import log_action
from app.services.inbox import ensure_inbox_folder


async def _sync_inbox_folders() -> None:
    db = get_db()
    doc_types = await db.document_types.find({}, {"slug": 1}).to_list(500)
    for doc_type in doc_types:
        ensure_inbox_folder(doc_type["slug"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    await _sync_inbox_folders()
    await log_action("system", "startup", "application", metadata={"version": "1.0.0"})
    yield
    await close_db()


app = FastAPI(
    title="PDF Comparison Platform",
    description="AI-powered enterprise PDF comparison against reference templates",
    version="1.0.0",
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
