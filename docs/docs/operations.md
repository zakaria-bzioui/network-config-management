# Operations

## Scheduled backup and audit (cron)

```cron
0 * * * *  NETCFG_USER=backup NETCFG_PASS_FILE=... netcfg backup -i /etc/netcfg/devices.yml --store /var/lib/netcfg
15 * * * * netcfg audit -i /etc/netcfg/devices.yml --store /var/lib/netcfg \
             --policy /etc/netcfg/policy.yml \
             --metrics /var/lib/node_exporter/textfile/netcfg.prom
```

Export `NETCFG_USER` and `NETCFG_PASS` from a root-only environment file (systemd
`EnvironmentFile=`), never from the inventory or the shell history.

## Change workflow

1. Edit variables or the template, run `netcfg render` and review the output.
2. Run the audit on the rendered file in CI (`make test` already does this for the example).
3. Push the change to the device through your normal change process.
4. The next `drift` run should report the change once; run `backup` to accept it as the new
   baseline, which creates a commit in the store.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Drift found with `--fail-on-drift`, a backup failure, or a score below `--min-score` |
| 2 | Invalid input (inventory, policy, template variables, missing collector settings) |

## Limits

- SSH collection has not been run against real devices in this repository's CI; it is a thin
  wrapper over netmiko. Test on a lab device first.
- Sanitization covers common Cisco IOS secret lines. Review the rules in `sanitize.py` for your
  platforms before storing configs somewhere shared.
- The `block_must_contain` rule is built for indented, line-based configs (IOS style).
