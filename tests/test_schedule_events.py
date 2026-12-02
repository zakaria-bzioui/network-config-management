from datetime import datetime

import pytest

from netcfg.cli import main
from netcfg.events import log_event, read_events
from netcfg.schedule import interval_minutes, is_daytime


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        (datetime(2026, 12, 2, 10, 0), 45),  # Wednesday morning
        (datetime(2026, 12, 2, 3, 0), 120),  # Wednesday night
        (datetime(2026, 12, 2, 20, 0), 120),  # evening cut-off
        (datetime(2026, 12, 5, 11, 0), 120),  # Saturday
    ],
)
def test_interval(when, expected):
    assert interval_minutes(when) == expected


def test_daytime_boundaries():
    assert is_daytime(datetime(2026, 12, 2, 7, 0))
    assert not is_daytime(datetime(2026, 12, 2, 6, 59))


def test_invalid_interval():
    with pytest.raises(ValueError, match="positive"):
        interval_minutes(datetime(2026, 12, 2, 10), day=0)


def test_event_log_roundtrip(tmp_path):
    log_event(tmp_path, "info", "one")
    log_event(tmp_path, "error", "two")
    events = read_events(tmp_path, limit=1)
    assert [e["message"] for e in events] == ["two"]
    assert read_events(tmp_path / "nothing") == []


def test_run_once_logs_summary_and_changes(tmp_path, capsys):
    from pathlib import Path

    fix = Path(__file__).parent / "fixtures"
    args = ["-i", str(fix / "inventory.yml"), "--source", str(fix / "configs")]
    store = str(tmp_path / "store")
    assert main(["run", *args, "--store", store, "--once"]) == 0
    capsys.readouterr()
    assert main(["events", "--store", store]) == 0
    assert "Collection finished: 2 device(s)" in capsys.readouterr().out


def test_schedule_command(capsys):
    assert main(["schedule", "--at", "2026-12-02T10:00:00"]) == 0
    assert capsys.readouterr().out.startswith("45 min")
