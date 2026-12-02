"""Generate device configuration from Jinja2 templates and validated variables."""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined


class RenderError(ValueError):
    pass


def validate_vars(data: dict) -> None:
    """Catch the mistakes that cause outages before anything is generated."""
    for key in ("hostname", "mgmt_ip", "mgmt_mask", "gateway", "vlans"):
        if key not in data:
            raise RenderError(f"missing variable '{key}'")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,62}", data["hostname"]):
        raise RenderError(f"invalid hostname '{data['hostname']}'")
    iface = ipaddress.ip_interface(f"{data['mgmt_ip']}/{data['mgmt_mask']}")
    if ipaddress.ip_address(data["gateway"]) not in iface.network:
        raise RenderError("gateway is not inside the management subnet")
    seen = set()
    for vlan in data["vlans"]:
        vid = vlan["id"]
        if not 1 <= vid <= 4094:
            raise RenderError(f"VLAN id out of range: {vid}")
        if vid in seen:
            raise RenderError(f"duplicate VLAN id: {vid}")
        seen.add(vid)


def render_config(template_dir: str | Path, template: str, variables: dict) -> str:
    validate_vars(variables)
    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    return env.get_template(template).render(**variables)


def load_vars(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
