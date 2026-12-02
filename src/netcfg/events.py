"""Append-only notification log (JSON lines) kept next to the config store.

It records collection summaries, failures and configuration changes. A Zabbix or
Alertmanager webhook can tail this file, or the metrics output can be used instead.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

LOG_NAME = "events.jsonl"


def log_event(store: str | Path, level: str, message: str) -> None:
    root = Path(store)
    root.mkdir(parents=True, exist_ok=True)
    entry = {"ts": datetime.now().isoformat(timespec="seconds"), "level": level, "message": message}
    with (root / LOG_NAME).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def read_events(store: str | Path, limit: int = 20) -> list[dict]:
    path = Path(store) / LOG_NAME
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines[-limit:]]
