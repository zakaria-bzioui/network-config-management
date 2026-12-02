"""Ways to fetch a running configuration.

FileCollector reads exported configs from a directory (lab, tests, offline audits).
SSHCollector uses netmiko, an optional dependency, and reads credentials from the
environment so nothing sensitive lives in the inventory or the repository.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from .inventory import Device


class CollectorError(RuntimeError):
    pass


class Collector(Protocol):
    def fetch(self, device: Device) -> str: ...


class FileCollector:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def fetch(self, device: Device) -> str:
        path = self.directory / f"{device.name}.cfg"
        if not path.is_file():
            raise CollectorError(f"{device.name}: no exported config at {path}")
        return path.read_text(encoding="utf-8")


class SSHCollector:
    COMMANDS = {
        "cisco_ios": "show running-config",
        "cisco_nxos": "show running-config",
        "juniper_junos": "show configuration | display set",
        "linux": "cat /etc/os-release",
    }

    def __init__(self, username_env: str = "NETCFG_USER", password_env: str = "NETCFG_PASS"):
        self.username = os.environ.get(username_env)
        self.password = os.environ.get(password_env)
        if not self.username or not self.password:
            raise CollectorError(f"set {username_env} and {password_env} in the environment")

    def fetch(self, device: Device) -> str:  # pragma: no cover - needs a real device
        try:
            from netmiko import ConnectHandler
        except ImportError as exc:
            raise CollectorError("install netmiko: pip install 'netcfg[ssh]'") from exc
        params = {
            "device_type": device.platform,
            "host": device.host,
            "username": self.username,
            "password": self.password,
            "conn_timeout": 15,
        }
        try:
            with ConnectHandler(**params) as conn:
                return conn.send_command(self.COMMANDS[device.platform])
        except Exception as exc:
            raise CollectorError(f"{device.name}: {exc}") from exc
