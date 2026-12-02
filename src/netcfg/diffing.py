"""Configuration drift detection."""

from __future__ import annotations

import difflib
import re

# Lines that change on every fetch and say nothing about real drift.
VOLATILE = [
    re.compile(r"^!\s*(Last configuration change|NVRAM config last updated).*$", re.I),
    re.compile(r"^!\s*Time:.*$", re.I),
    re.compile(r"^ntp clock-period .*$", re.I),
    re.compile(r"^Building configuration\.\.\.$", re.I),
    re.compile(r"^Current configuration : \d+ bytes$", re.I),
]


def normalize(config: str) -> list[str]:
    lines = []
    for line in config.splitlines():
        line = line.rstrip()
        if any(p.match(line) for p in VOLATILE):
            continue
        lines.append(line)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def unified_diff(old: str, new: str, name: str = "device") -> list[str]:
    return list(
        difflib.unified_diff(
            normalize(old), normalize(new), f"{name} (stored)", f"{name} (live)", lineterm=""
        )
    )


def has_drift(old: str, new: str) -> bool:
    return normalize(old) != normalize(new)


def change_summary(diff: list[str]) -> dict[str, int]:
    added = sum(1 for d in diff if d.startswith("+") and not d.startswith("+++"))
    removed = sum(1 for d in diff if d.startswith("-") and not d.startswith("---"))
    return {"added": added, "removed": removed}
