from datetime import datetime, timezone
from typing import Any

from app.core.database import get_db


async def log_action(
    actor: str,
    action: str,
    entity: str,
    entity_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    db = get_db()
    await db.audit_log.insert_one(
        {
            "actor": actor,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "metadata": metadata or {},
            "created_at": datetime.now(timezone.utc),
        }
    )
