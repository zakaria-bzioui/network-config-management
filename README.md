# netcfg: network configuration management

[![CI](https://github.com/zakaria-bzioui/network-config-management/actions/workflows/ci.yml/badge.svg)](https://github.com/zakaria-bzioui/network-config-management/actions/workflows/ci.yml)

A small, tested Python toolkit for the four jobs of network configuration management:

1. **Backup** running configs into a git repository, secrets masked, one commit per real change.
2. **Drift detection**: compare live configs with the stored baseline, ignoring timestamp noise.
3. **Compliance audit** against a YAML hardening policy, with a weighted 0-100 score.
4. **Config generation** from Jinja2 templates with validated variables.

Built for a park of access switches: a device inventory with an `enabled` flag (decommissioned or
in-maintenance switches are skipped and counted), a day/night collection schedule, a collection
summary and a notification log, and change tracking per device through git history.

Audit and drift results are exported as Prometheus metrics, so they plug into Grafana and
Alertmanager (see the companion repos on the same account for a full Zabbix / Prometheus / Grafana stack).

See [docs/architecture.md](docs/architecture.md) for the design and
[docs/operations.md](docs/operations.md) for scheduling, workflow and limits.

## Quick start (no devices needed)

```bash
make install
make test
make demo
```

`make demo` backs up two sample switches, audits them and renders a new config.

## Example

```text
$ netcfg backup -i inventory/devices.example.yml --source tests/fixtures/configs --store backups
sw-lab-01            new
sw-lab-02            new
sw-lab-03            disabled (skipped)
Collection finished: 2 device(s) (2 success, 0 failed, 1 disabled)

$ netcfg audit -i inventory/devices.example.yml --source tests/fixtures/configs \
    --policy policies/cisco_ios_baseline.yml
sw-lab-01            score=100.0  failed=0
sw-lab-02            score= 19.7  failed=12
  [high    ] AAA-01 AAA new-model enabled: missing: ^aaa new-model$
  [critical] PWD-03 No plain-text enable password: found: enable password <removed>
  ...
```

`sw-lab-02` is a deliberately bad sample config. `make demo` reproduces this output.

## Commands

| Command | What it does |
| --- | --- |
| `netcfg backup -i INV --store DIR [--source DIR]` | Fetch, sanitize, commit to git |
| `netcfg drift -i INV --store DIR [--fail-on-drift]` | Diff live vs stored baseline |
| `netcfg audit -i INV --policy P [--store DIR] [--metrics FILE] [--min-score N]` | Compliance + metrics |
| `netcfg render --template T --vars V [--out FILE]` | Generate a config |
| `netcfg history DEVICE --store DIR` | Commit history of one device |
| `netcfg run -i INV --store DIR [--once]` | Collect continuously: every 45 min on weekdays 07:00-20:00, every 2 h at night and weekends (configurable) |
| `netcfg schedule [--at ISO]` | Show which interval applies at a given time |
| `netcfg events --store DIR` | Notification log: collection summaries, failures, config changes |

Without `--source` the tool connects over SSH with netmiko (`pip install '.[ssh]'`) using
`NETCFG_USER` and `NETCFG_PASS` from the environment.

## Writing policies

```yaml
rules:
  - id: SSH-01
    title: SSH version 2 only
    type: must_contain          # or must_not_contain, block_must_contain
    severity: high              # low | medium | high | critical
    patterns: ['^ip ssh version 2$']
```

The included [Cisco IOS baseline](policies/cisco_ios_baseline.yml) has 14 rules (AAA, passwords,
SSH, SNMP, logging, NTP, services, banner, port security).

## Status and honesty

- Unit and end-to-end tests run in CI on Python 3.10 and 3.12 (backup, drift and audit cycle on
  fixture configs, template rendering, policy and inventory validation).
- The SSH collector is a thin netmiko wrapper and has not been run against real hardware here.
- Sample configs and addresses are lab values (RFC 1918 / example domains).

## License

MIT, Zakaria Bzioui.
