import io
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from app.core.database import get_gridfs


async def upload_file(content: bytes, filename: str, metadata: dict[str, Any] | None = None) -> str:
    bucket = get_gridfs()
    meta = metadata or {}
    meta["filename"] = filename
    file_id = await bucket.upload_from_stream(filename, io.BytesIO(content), metadata=meta)
    return str(file_id)


async def download_file(file_id: str) -> tuple[bytes, dict[str, Any]]:
    bucket = get_gridfs()
    stream = io.BytesIO()
    grid_out = await bucket.open_download_stream(ObjectId(file_id))
    content = await grid_out.read()
    metadata = grid_out.metadata or {}
    filename = grid_out.filename or metadata.get("filename", "file.pdf")
    metadata["filename"] = filename
    return content, metadata


async def delete_file(file_id: str) -> None:
    bucket = get_gridfs()
    await bucket.delete(ObjectId(file_id))
