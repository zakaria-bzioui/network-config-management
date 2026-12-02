"""Command line interface: backup, drift, audit, render, history."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .collectors import Collector, CollectorError, FileCollector, SSHCollector
from .compliance import PolicyError, audit, load_policy, score, to_dicts
from .diffing import change_summary, has_drift, unified_diff
from .events import log_event, read_events
from .inventory import InventoryError, load_inventory
from .metrics import render_metrics
from .render import RenderError, load_vars, render_config
from .sanitize import sanitize
from .schedule import interval_minutes, is_daytime
from .store import ConfigStore


def _collector(args: argparse.Namespace) -> Collector:
    if args.source:
        return FileCollector(args.source)
    return SSHCollector()


def cmd_backup(args: argparse.Namespace) -> int:
    store = ConfigStore(args.store)
    collector = _collector(args)
    counts = {"new": 0, "changed": 0, "unchanged": 0, "error": 0, "disabled": 0}
    for device in load_inventory(args.inventory):
        if not device.enabled:
            counts["disabled"] += 1
            print(f"{device.name:<20} disabled (skipped)")
            continue
        try:
            state = store.save(device.name, collector.fetch(device))
            counts[state] += 1
            print(f"{device.name:<20} {state}")
            if state == "changed":
                log_event(args.store, "warning", f"{device.name}: configuration changed")
        except CollectorError as exc:
            counts["error"] += 1
            print(f"{device.name:<20} ERROR {exc}", file=sys.stderr)
            log_event(args.store, "error", f"{device.name}: {exc}")
    ok = counts["new"] + counts["changed"] + counts["unchanged"]
    summary = (
        f"Collection finished: {ok + counts['error']} device(s) "
        f"({ok} success, {counts['error']} failed, {counts['disabled']} disabled)"
    )
    print(summary)
    log_event(args.store, "info", summary)
    return 1 if counts["error"] else 0


def cmd_schedule(args: argparse.Namespace) -> int:
    when = datetime.fromisoformat(args.at) if args.at else datetime.now()
    minutes = interval_minutes(when, args.day_interval, args.night_interval)
    print(f"{minutes} min ({'day' if is_daytime(when) else 'night/weekend'})")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Collect on a schedule: short interval in the day, long at night and on weekends."""
    while True:
        code = cmd_backup(args)
        if args.once:
            return code
        wait = interval_minutes(datetime.now(), args.day_interval, args.night_interval)
        print(f"next collection in {wait} min")
        time.sleep(wait * 60)


def cmd_events(args: argparse.Namespace) -> int:
    for event in read_events(args.store, args.limit):
        print(f"{event['ts']}  {event['level']:<7} {event['message']}")
    return 0


def cmd_drift(args: argparse.Namespace) -> int:
    store = ConfigStore(args.store)
    collector = _collector(args)
    drifted = 0
    for device in load_inventory(args.inventory):
        if not device.enabled:
            continue
        baseline = store.read(device.name)
        if baseline is None:
            print(f"{device.name:<20} NO BASELINE (run backup first)")
            drifted += 1
            continue
        live = sanitize(collector.fetch(device))
        if has_drift(baseline, live):
            drifted += 1
            diff = unified_diff(baseline, live, device.name)
            summary = change_summary(diff)
            print(f"{device.name:<20} DRIFT +{summary['added']} -{summary['removed']}")
            print("\n".join(diff))
        else:
            print(f"{device.name:<20} ok")
    return 1 if drifted and args.fail_on_drift else 0


def cmd_audit(args: argparse.Namespace) -> int:
    policy = load_policy(args.policy)
    collector = _collector(args)
    store = ConfigStore(args.store) if args.store else None
    report, metrics = [], []
    for device in load_inventory(args.inventory):
        if not device.enabled:
            continue
        live = sanitize(collector.fetch(device))
        findings = audit(live, policy)
        baseline = store.read(device.name) if store else None
        drift = bool(baseline is not None and has_drift(baseline, live))
        result = {
            "device": device.name,
            "site": device.site,
            "score": score(findings),
            "failed": sum(1 for f in findings if not f.passed),
            "drift": drift,
        }
        metrics.append(result)
        report.append({**result, "findings": to_dicts(findings)})
    if args.metrics:
        Path(args.metrics).write_text(render_metrics(metrics), encoding="utf-8")
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        for item in report:
            print(f"{item['device']:<20} score={item['score']:>5}  failed={item['failed']}")
            for f in item["findings"]:
                if not f["passed"]:
                    print(f"  [{f['severity']:<8}] {f['rule_id']} {f['title']}: {f['detail']}")
    worst = min((r["score"] for r in report), default=100.0)
    return 1 if worst < args.min_score else 0


def cmd_render(args: argparse.Namespace) -> int:
    template = Path(args.template)
    text = render_config(template.parent, template.name, load_vars(args.vars))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    for line in ConfigStore(args.store).history(args.device, args.limit):
        print(line)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="netcfg", description=__doc__)
    parser.add_argument("--version", action="version", version=f"netcfg {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("-i", "--inventory", required=True)
        p.add_argument("--source", help="directory of exported configs (default: SSH)")

    p = sub.add_parser("backup", help="fetch, sanitize and commit configs")
    common(p)
    p.add_argument("--store", required=True)
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("run", help="collect continuously on a day/night schedule")
    common(p)
    p.add_argument("--store", required=True)
    p.add_argument("--once", action="store_true", help="run one collection and exit")
    p.add_argument("--day-interval", type=int, default=45, help="minutes, weekdays 07:00-20:00")
    p.add_argument("--night-interval", type=int, default=120, help="minutes, nights and weekends")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("schedule", help="show the collection interval for a given time")
    p.add_argument("--at", help="ISO datetime, default now")
    p.add_argument("--day-interval", type=int, default=45)
    p.add_argument("--night-interval", type=int, default=120)
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("events", help="show the notification log of collections and changes")
    p.add_argument("--store", required=True)
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_events)

    p = sub.add_parser("drift", help="compare live configs with the stored baseline")
    common(p)
    p.add_argument("--store", required=True)
    p.add_argument("--fail-on-drift", action="store_true")
    p.set_defaults(func=cmd_drift)

    p = sub.add_parser("audit", help="check configs against a compliance policy")
    common(p)
    p.add_argument("--policy", required=True)
    p.add_argument("--store", help="enable drift flag in metrics")
    p.add_argument("--metrics", help="write Prometheus textfile metrics here")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("--min-score", type=float, default=0.0, help="exit 1 below this score")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("render", help="generate a config from a template")
    p.add_argument("--template", required=True)
    p.add_argument("--vars", required=True)
    p.add_argument("--out")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("history", help="show commit history of a device config")
    p.add_argument("--store", required=True)
    p.add_argument("device")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_history)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (InventoryError, PolicyError, RenderError, CollectorError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
