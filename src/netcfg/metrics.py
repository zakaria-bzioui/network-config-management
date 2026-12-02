"""Prometheus textfile-collector output, so audits and drift show up in Grafana and alerts."""

from __future__ import annotations

_METRICS = [
    ("netcfg_compliance_score", "Weighted compliance score, 0-100.", "score"),
    ("netcfg_failed_rules", "Number of failed compliance rules.", "failed"),
    ("netcfg_config_drift", "1 if the live config differs from the stored baseline.", "drift"),
]


def render_metrics(results: list[dict]) -> str:
    """results: [{device, site, score, failed, drift}]"""
    lines: list[str] = []
    for name, help_text, key in _METRICS:
        lines += [f"# HELP {name} {help_text}", f"# TYPE {name} gauge"]
        for r in results:
            value = int(r[key]) if key == "drift" else r[key]
            lines.append(f'{name}{{device="{r["device"]}",site="{r["site"]}"}} {value}')
    return "\n".join(lines) + "\n"
