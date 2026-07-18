from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.settings import settings


class LiveAuditLog:
    def __init__(self) -> None:
        configured = Path(settings.LIVE_AUDIT_DIR)
        if not configured.is_absolute():
            backend_root = Path(__file__).resolve().parents[2]
            if configured.parts and configured.parts[0].lower() == "backend":
                configured = Path(*configured.parts[1:])
            configured = backend_root / configured

        configured.mkdir(parents=True, exist_ok=True)
        self.directory = configured
        self.log_file = configured / "events.jsonl"
        self.snapshot_file = configured / "last_snapshot.json"
        self._lock = threading.RLock()

    def event(
        self,
        event_type: str,
        *,
        user_id: int | None,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "event_type": event_type,
            "user_id": user_id,
            "payload": payload,
        }
        with self._lock:
            with self.log_file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def save_snapshot(self, snapshot: dict[str, Any]) -> None:
        temp = self.snapshot_file.with_suffix(".tmp")
        temp.write_text(
            json.dumps(snapshot, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temp.replace(self.snapshot_file)

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        if not self.log_file.exists():
            return []
        lines = self.log_file.read_text(encoding="utf-8").splitlines()
        result = []
        for line in lines[-max(1, min(limit, 500)):]:
            try:
                result.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return result


live_audit_log = LiveAuditLog()
