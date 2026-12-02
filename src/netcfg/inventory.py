"""Device inventory loading and validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

KNOWN_PLATFORMS = {"cisco_ios", "cisco_nxos", "juniper_junos", "linux"}


class InventoryError(ValueError):
    pass


@dataclass(frozen=True)
class Device:
    name: str
    host: str
    platform: str = "cisco_ios"
    role: str = "access"
    site: str = "default"
    tags: tuple[str, ...] = field(default_factory=tuple)
    enabled: bool = True


def load_inventory(path: str | Path) -> list[Device]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    raw = data.get("devices")
    if not isinstance(raw, list) or not raw:
        raise InventoryError("inventory must contain a non-empty 'devices' list")
    devices: list[Device] = []
    seen: set[str] = set()
    for item in raw:
        for key in ("name", "host"):
            if key not in item:
                raise InventoryError(f"device is missing '{key}': {item!r}")
        if item["name"] in seen:
            raise InventoryError(f"duplicate device name: {item['name']}")
        seen.add(item["name"])
        platform = item.get("platform", "cisco_ios")
        if platform not in KNOWN_PLATFORMS:
            raise InventoryError(f"{item['name']}: unknown platform '{platform}'")
        devices.append(
            Device(
                name=item["name"],
                host=item["host"],
                platform=platform,
                role=item.get("role", "access"),
                site=item.get("site", "default"),
                tags=tuple(item.get("tags", [])),
                enabled=bool(item.get("enabled", True)),
            )
        )
    return devices
