"""Mask secrets before a configuration is stored or diffed."""

from __future__ import annotations

import re

MASK = "<removed>"

# (pattern, replacement). Each rule is applied to the whole config, line by line.
_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(\s*enable (?:secret|password)(?: \d)?) \S+", re.M), rf"\1 {MASK}"),
    (
        re.compile(r"^(\s*username \S+ (?:privilege \d+ )?(?:secret|password)(?: \d)?) \S+", re.M),
        rf"\1 {MASK}",
    ),
    (re.compile(r"^(\s*snmp-server community) \S+", re.M), rf"\1 {MASK}"),
    (re.compile(r"^(\s*(?:password|key|key-string)(?: \d)?) \S+$", re.M), rf"\1 {MASK}"),
    (re.compile(r"^(\s*(?:tacacs|radius)-server .*\bkey(?: \d)?) \S+", re.M), rf"\1 {MASK}"),
]


def sanitize(config: str) -> str:
    """Return config with passwords, community strings and keys masked."""
    out = config
    for pattern, repl in _RULES:
        out = pattern.sub(repl, out)
    return out
