import asyncio
import logging
import sys
import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("watcher")

API_BASE = f"http://localhost:{settings.api_port}/api"
INBOX = Path(settings.watch_inbox_path)
PROCESSED_SUFFIX = ".processed"


class PDFHandler(FileSystemEventHandler):
    def __init__(self) -> None:
        self._processing: set[str] = set()

    def on_created(self, event):
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.suffix.lower() != ".pdf":
            return
        asyncio.run(self._process_file(path))

    async def _process_file(self, path: Path) -> None:
        key = str(path)
        if key in self._processing:
            return
        self._processing.add(key)

        try:
            await asyncio.sleep(1)
            if not path.exists():
                return

            doc_type_slug = path.parent.name if path.parent != INBOX else ""
            async with httpx.AsyncClient(timeout=120.0) as client:
                types_resp = await client.get(f"{API_BASE}/document-types")
                types_resp.raise_for_status()
                doc_types = types_resp.json()
                if not doc_type_slug:
                    logger.error(
                        "PDF dropped in inbox root. Place files in a subfolder matching the document type slug: %s/{slug}/",
                        INBOX,
                    )
                    return
                doc_type = next((t for t in doc_types if t["slug"] == doc_type_slug), None)
                if not doc_type:
                    logger.error(
                        "No document type with slug '%s'. Create the type in the UI first (folder is auto-created).",
                        doc_type_slug,
                    )
                    return

                with open(path, "rb") as f:
                    files = {"file": (path.name, f, "application/pdf")}
                    resp = await client.post(
                        f"{API_BASE}/jobs/compare",
                        params={"document_type_id": doc_type["id"], "triggered_by": "folder_watch"},
                        files=files,
                    )
                    resp.raise_for_status()
                    job = resp.json()
                    logger.info("Comparison job created: %s for %s", job["id"], path.name)

            done_path = path.with_suffix(path.suffix + PROCESSED_SUFFIX)
            path.rename(done_path)
        except Exception as exc:
            logger.error("Failed to process %s: %s", path, exc)
        finally:
            self._processing.discard(key)


def main():
    INBOX.mkdir(parents=True, exist_ok=True)
    handler = PDFHandler()
    observer = Observer()
    observer.schedule(handler, str(INBOX), recursive=True)
    observer.start()
    logger.info("Watching inbox: %s", INBOX)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()


if __name__ == "__main__":
    main()
