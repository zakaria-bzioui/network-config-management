from pathlib import Path

import pytest

from netcfg.compliance import PolicyError, audit, load_policy, score
from netcfg.diffing import change_summary, has_drift, normalize, unified_diff
from netcfg.inventory import InventoryError, load_inventory
from netcfg.metrics import render_metrics
from netcfg.sanitize import sanitize

FIX = Path(__file__).parent / "fixtures"
POLICY = Path(__file__).parent.parent / "policies" / "cisco_ios_baseline.yml"


def cfg(name: str) -> str:
    return (FIX / "configs" / f"{name}.cfg").read_text()


def test_sanitize_masks_secrets():
    out = sanitize(cfg("sw-lab-01") + "tacacs-server host 10.0.0.9 key 7 0822455D0A16\n")
    assert "hashedhashed" not in out
    assert "verysecret" not in out
    assert "S3cr3tRO" not in out
    assert "0822455D0A16" not in out
    assert "enable secret 5 <removed>" in out
    assert "hostname sw-lab-01" in out


def test_sanitize_plain_enable_password():
    assert "cisco123" not in sanitize(cfg("sw-lab-02"))


def test_volatile_lines_ignored():
    a = cfg("sw-lab-01")
    b = a.replace("10:02:11 UTC Mon Nov 2 2026", "11:45:00 UTC Tue Nov 3 2026").replace(
        "2210 bytes", "2214 bytes"
    )
    assert not has_drift(a, b)
    assert "Building configuration..." not in normalize(a)


def test_real_change_is_drift():
    a = cfg("sw-lab-01")
    b = a.replace("ntp server 10.10.99.2", "ntp server 8.8.8.8")
    assert has_drift(a, b)
    summary = change_summary(unified_diff(a, b, "sw-lab-01"))
    assert summary == {"added": 1, "removed": 1}


def test_compliant_device_scores_high():
    policy = load_policy(POLICY)
    findings = audit(sanitize(cfg("sw-lab-01")), policy)
    failed = {f.rule_id for f in findings if not f.passed}
    assert failed <= {"PORT-01", "LOG-02"}
    assert score(findings) >= 85


def test_noncompliant_device_fails_critical_rules():
    policy = load_policy(POLICY)
    findings = {f.rule_id: f for f in audit(cfg("sw-lab-02"), policy)}
    assert not findings["PWD-03"].passed
    assert not findings["SNMP-01"].passed
    assert not findings["SSH-02"].passed
    assert not findings["SSH-03"].passed
    assert findings["SSH-01"].passed
    assert score(list(findings.values())) < 50


def test_port_security_block_rule_reports_interface():
    policy = load_policy(POLICY)
    findings = {f.rule_id: f for f in audit(cfg("sw-lab-02"), policy)}
    assert "GigabitEthernet0/1" in findings["PORT-01"].detail
    assert "GigabitEthernet0/2" not in findings["PORT-01"].detail


def test_policy_validation(tmp_path):
    bad = tmp_path / "p.yml"
    bad.write_text("rules:\n  - {id: A, title: t, type: nope, severity: low}\n")
    with pytest.raises(PolicyError):
        load_policy(bad)


def test_inventory_validation(tmp_path):
    inv = tmp_path / "i.yml"
    inv.write_text("devices:\n  - {name: a, host: 1.1.1.1}\n  - {name: a, host: 1.1.1.2}\n")
    with pytest.raises(InventoryError):
        load_inventory(inv)
    assert [d.name for d in load_inventory(FIX / "inventory.yml")] == [
        "sw-lab-01",
        "sw-lab-02",
        "sw-lab-03",
    ]


def test_metrics_format():
    text = render_metrics(
        [{"device": "sw1", "site": "lab", "score": 91.5, "failed": 2, "drift": True}]
    )
    assert 'netcfg_compliance_score{device="sw1",site="lab"} 91.5' in text
    assert 'netcfg_config_drift{device="sw1",site="lab"} 1' in text
    assert "# TYPE netcfg_failed_rules gauge" in text


def test_disabled_device_is_loaded_but_flagged():
    devices = {d.name: d for d in load_inventory(FIX / "inventory.yml")}
    assert devices["sw-lab-03"].enabled is False
    assert devices["sw-lab-01"].enabled is True
