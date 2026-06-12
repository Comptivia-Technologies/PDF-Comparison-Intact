from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase, AsyncIOMotorGridFSBucket

from app.core.config import settings

client: AsyncIOMotorClient | None = None
db: AsyncIOMotorDatabase | None = None
gridfs_bucket: AsyncIOMotorGridFSBucket | None = None


async def connect_db() -> None:
    global client, db, gridfs_bucket
    client = AsyncIOMotorClient(settings.mongodb_url)
    db = client[settings.mongodb_db]
    gridfs_bucket = AsyncIOMotorGridFSBucket(db)
    await _ensure_indexes()


async def close_db() -> None:
    global client, db, gridfs_bucket
    if client:
        client.close()
    client = None
    db = None
    gridfs_bucket = None


def get_db() -> AsyncIOMotorDatabase:
    if db is None:
        raise RuntimeError("Database not initialized")
    return db


def get_gridfs() -> AsyncIOMotorGridFSBucket:
    if gridfs_bucket is None:
        raise RuntimeError("GridFS not initialized")
    return gridfs_bucket


async def _ensure_indexes() -> None:
    assert db is not None
    await db.document_types.create_index("slug", unique=True)
    await db.templates.create_index([("document_type_id", 1), ("is_active", 1)])
    await db.field_rules.create_index([("document_type_id", 1), ("is_active", 1)])
    await db.comparison_jobs.create_index([("status", 1), ("created_at", -1)])
    await db.comparison_jobs.create_index("document_type_id")
    await db.comparison_results.create_index("job_id", unique=True)
    await db.ai_suggestions.create_index([("document_type_id", 1), ("status", 1)])
    await db.audit_log.create_index([("created_at", -1)])
