"""Policy-based compliance audit of device configurations.

A policy is a YAML file with a list of rules. Supported rule types:

  must_contain        every pattern must match at least one line
  must_not_contain    no line may match `pattern`
  block_must_contain  for each top-level block whose header matches `block`
                      (e.g. 'interface .*'), every child pattern must be present;
                      headers matching `skip` are ignored
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

SEVERITIES = {"low": 1, "medium": 3, "high": 5, "critical": 8}
RULE_TYPES = {"must_contain", "must_not_contain", "block_must_contain"}


class PolicyError(ValueError):
    pass


@dataclass
class Finding:
    rule_id: str
    severity: str
    title: str
    passed: bool
    detail: str = ""


def load_policy(path: str | Path) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    rules = data.get("rules")
    if not isinstance(rules, list) or not rules:
        raise PolicyError("policy must define a non-empty 'rules' list")
    ids: set[str] = set()
    for rule in rules:
        for key in ("id", "title", "type", "severity"):
            if key not in rule:
                raise PolicyError(f"rule missing '{key}': {rule!r}")
        if rule["id"] in ids:
            raise PolicyError(f"duplicate rule id {rule['id']}")
        ids.add(rule["id"])
        if rule["type"] not in RULE_TYPES:
            raise PolicyError(f"{rule['id']}: unknown type {rule['type']}")
        if rule["severity"] not in SEVERITIES:
            raise PolicyError(f"{rule['id']}: unknown severity {rule['severity']}")
    return data


def _blocks(config: str, opener: str) -> list[tuple[str, list[str]]]:
    """Return (header, child lines) for every top-level block whose header matches."""
    pattern = re.compile(opener)
    blocks: list[tuple[str, list[str]]] = []
    current: tuple[str, list[str]] | None = None
    for line in config.splitlines():
        if line and not line[0].isspace() and line.strip() != "!":
            if current:
                blocks.append(current)
            current = (line, []) if pattern.match(line) else None
        elif current is not None and line.strip() and line.strip() != "!":
            current[1].append(line.strip())
    if current:
        blocks.append(current)
    return blocks


def _check(rule: dict, config: str) -> tuple[bool, str]:
    lines = [ln.strip() for ln in config.splitlines()]
    kind = rule["type"]
    if kind == "must_contain":
        missing = [p for p in rule["patterns"] if not any(re.search(p, ln) for ln in lines)]
        return (not missing, "missing: " + ", ".join(missing) if missing else "")
    if kind == "must_not_contain":
        hits = [ln for ln in lines if re.search(rule["pattern"], ln)]
        return (not hits, "found: " + "; ".join(hits[:3]) if hits else "")
    skip = re.compile(rule["skip"]) if rule.get("skip") else None
    bad = []
    for header, children in _blocks(config, rule["block"]):
        if skip and skip.search(header):
            continue
        absent = [p for p in rule["patterns"] if not any(re.search(p, c) for c in children)]
        if absent:
            bad.append(f"{header.strip()} lacks {', '.join(absent)}")
    more = f" (+{len(bad) - 5} more)" if len(bad) > 5 else ""
    return (not bad, "; ".join(bad[:5]) + more if bad else "")


def audit(config: str, policy: dict) -> list[Finding]:
    findings = []
    for rule in policy["rules"]:
        passed, detail = _check(rule, config)
        findings.append(Finding(rule["id"], rule["severity"], rule["title"], passed, detail))
    return findings


def score(findings: list[Finding]) -> float:
    """Weighted compliance score from 0 to 100."""
    total = sum(SEVERITIES[f.severity] for f in findings)
    ok = sum(SEVERITIES[f.severity] for f in findings if f.passed)
    return round(100 * ok / total, 1) if total else 100.0


def to_dicts(findings: list[Finding]) -> list[dict]:
    return [asdict(f) for f in findings]
