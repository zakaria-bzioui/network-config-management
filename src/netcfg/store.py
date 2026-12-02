"""Versioned configuration store backed by a git repository."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .diffing import has_drift
from .sanitize import sanitize


class ConfigStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def _git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout

    def init(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if not (self.root / ".git").exists():
            self._git("init", "-q")
            self._git("config", "user.name", "netcfg")
            self._git("config", "user.email", "netcfg@localhost")

    def path_for(self, name: str) -> Path:
        return self.root / f"{name}.cfg"

    def read(self, name: str) -> str | None:
        path = self.path_for(name)
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def save(self, name: str, config: str) -> str:
        """Store a sanitized config. Returns 'new', 'changed' or 'unchanged'."""
        self.init()
        clean = sanitize(config).rstrip() + "\n"
        previous = self.read(name)
        if previous is not None and not has_drift(previous, clean):
            return "unchanged"
        self.path_for(name).write_text(clean, encoding="utf-8")
        self._git("add", f"{name}.cfg")
        state = "new" if previous is None else "changed"
        self._git("commit", "-q", "-m", f"{name}: {state} configuration")
        return state

    def history(self, name: str, limit: int = 10) -> list[str]:
        out = self._git(
            "log", f"-{limit}", "--format=%h %ad %s", "--date=short", "--", f"{name}.cfg"
        )
        return out.splitlines()
