# Architecture

```mermaid
flowchart LR
  INV[inventory.yml] --> CLI
  DEV[(Devices via SSH)] -->|SSHCollector| CLI
  EXP[(Exported configs)] -->|FileCollector| CLI
  CLI[netcfg CLI] --> SAN[sanitize]
  SAN --> STORE[(git store: one file per device)]
  SAN --> DIFF[drift detection]
  STORE --> DIFF
  SAN --> AUD[compliance audit]
  POL[policy.yml] --> AUD
  AUD --> PROM[Prometheus textfile]
  DIFF --> PROM
  PROM --> GRAF[Grafana / Alertmanager]
  TPL[Jinja2 templates + vars] --> REN[render + validation] --> CFG[candidate config]
  CFG --> AUD
```

## Design decisions

- **Sanitize before anything else.** Passwords, secrets, SNMP communities and keys are masked
  before a config is stored, diffed or audited. The git history never holds a credential.
- **Noise-free drift.** Lines that change on every fetch (timestamps, byte counts) are ignored,
  so a drift alert always means a real change.
- **Git as the audit trail.** A commit is only created when something really changed. `netcfg
  history DEVICE` shows who/when, and `git diff` works as usual.
- **Policy as data.** Compliance rules live in YAML, not code. Three rule types cover most
  hardening checks: `must_contain`, `must_not_contain`, `block_must_contain` (per interface or
  per line block). Severities are weighted into a 0-100 score.
- **Generate, then audit.** Templates are rendered from validated variables (hostname, subnet and
  gateway consistency, VLAN ids). The rendered output is itself audited by the same policy in
  the test suite, so a template cannot silently drift away from the baseline.
- **Collectors are pluggable.** `FileCollector` for labs, tests and offline audits; `SSHCollector`
  (netmiko) reads credentials from `NETCFG_USER` / `NETCFG_PASS` environment variables.

## Metrics

| Metric | Meaning |
| --- | --- |
| `netcfg_compliance_score{device,site}` | Weighted score 0-100 |
| `netcfg_failed_rules{device,site}` | Count of failed rules |
| `netcfg_config_drift{device,site}` | 1 when live differs from the stored baseline |

Write them with `--metrics /var/lib/node_exporter/textfile/netcfg.prom` and let node-exporter's
textfile collector expose them.

Example Prometheus alert rules:

```yaml
groups:
  - name: netcfg
    rules:
      - alert: ConfigDrift
        expr: netcfg_config_drift == 1
        for: 5m
        labels: { severity: warning }
        annotations:
          summary: "Unplanned config change on {{ $labels.device }}"
      - alert: ComplianceLow
        expr: netcfg_compliance_score < 80
        for: 15m
        labels: { severity: warning }
        annotations:
          summary: "{{ $labels.device }} compliance score {{ $value }}"
```
