import json
import shutil
import subprocess
from pathlib import Path

import pytest
from jinja2 import UndefinedError

from netcfg.cli import main
from netcfg.compliance import audit, load_policy, score
from netcfg.render import RenderError, load_vars, render_config, validate_vars

ROOT = Path(__file__).parent.parent
FIX = Path(__file__).parent / "fixtures"


def test_rendered_config_passes_baseline():
    variables = load_vars(ROOT / "templates" / "vars_example.yml")
    text = render_config(ROOT / "templates", "cisco_access_switch.j2", variables)
    assert "hostname sw-lab-01" in text
    assert "vlan 99" in text
    findings = audit(text, load_policy(ROOT / "policies" / "cisco_ios_baseline.yml"))
    failed = [f.rule_id for f in findings if not f.passed]
    assert failed == []
    assert score(findings) == 100.0


@pytest.mark.parametrize(
    "change",
    [
        {"hostname": "bad host!"},
        {"gateway": "192.168.5.1"},
        {"vlans": [{"id": 10, "name": "A"}, {"id": 10, "name": "B"}]},
        {"vlans": [{"id": 5000, "name": "X"}]},
    ],
)
def test_validation_rejects_bad_vars(change):
    variables = load_vars(ROOT / "templates" / "vars_example.yml") | change
    with pytest.raises(RenderError):
        validate_vars(variables)


def test_missing_variable_is_an_error():
    variables = load_vars(ROOT / "templates" / "vars_example.yml")
    del variables["syslog_host"]
    with pytest.raises(UndefinedError):
        render_config(ROOT / "templates", "cisco_access_switch.j2", variables)


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_backup_drift_audit_cycle(tmp_path, capsys):
    store = tmp_path / "store"
    src = FIX / "configs"
    inv = str(FIX / "inventory.yml")

    assert main(["backup", "-i", inv, "--source", str(src), "--store", str(store)]) == 0
    out = capsys.readouterr().out
    assert "new" in out
    assert "sw-lab-03" in out and "disabled" in out
    assert "(2 success, 0 failed, 1 disabled)" in out
    # second run: nothing changed, no new commit
    main(["backup", "-i", inv, "--source", str(src), "--store", str(store)])
    assert capsys.readouterr().out.count("unchanged") == 2
    log = subprocess.run(
        ["git", "-C", str(store), "log", "--oneline"], capture_output=True, text=True, check=True
    ).stdout
    assert len(log.splitlines()) == 2

    # secrets never reach the store
    stored = (store / "sw-lab-02.cfg").read_text()
    assert "cisco123" not in stored

    # simulate an out-of-band change on the live device
    live = tmp_path / "live"
    shutil.copytree(src, live)
    changed = (live / "sw-lab-01.cfg").read_text().replace("10.10.99.2", "10.66.66.66")
    (live / "sw-lab-01.cfg").write_text(changed)
    code = main(
        ["drift", "-i", inv, "--source", str(live), "--store", str(store), "--fail-on-drift"]
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "sw-lab-01" in out and "DRIFT +1 -1" in out

    metrics = tmp_path / "netcfg.prom"
    code = main(
        [
            "audit",
            "-i",
            inv,
            "--source",
            str(live),
            "--store",
            str(store),
            "--policy",
            str(ROOT / "policies" / "cisco_ios_baseline.yml"),
            "--metrics",
            str(metrics),
            "--min-score",
            "80",
            "--format",
            "json",
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == 1  # sw-lab-02 is below the threshold
    assert {r["device"]: r["drift"] for r in report} == {
        "sw-lab-01": True,
        "sw-lab-02": False,
    }
    assert 'netcfg_config_drift{device="sw-lab-01",site="lab"} 1' in metrics.read_text()


def test_cli_render(tmp_path):
    out = tmp_path / "sw.cfg"
    code = main(
        [
            "render",
            "--template",
            str(ROOT / "templates" / "cisco_access_switch.j2"),
            "--vars",
            str(ROOT / "templates" / "vars_example.yml"),
            "--out",
            str(out),
        ]
    )
    assert code == 0 and "banner login" in out.read_text()
