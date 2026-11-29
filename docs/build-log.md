# Build log

Dated notes from building and rebuilding the lab: what broke, how it was fixed, and measured
rebuild times. `scripts/rebuild_timed.sh` appends to the table automatically.

## Rebuild timings

| Date | Run | Duration | Resources |
|---|---|---|---|

## Notes

- 2026-11-29: v1 of the full build in code. Offline checks pass (terraform validate + mocked
  `terraform test`, ansible-lint production profile, 20 Python tests). Zabbix + Grafana stack
  run locally in Docker: the bootstrap configured hosts, templates and Telegram alerting, and a
  second run changed nothing. Not yet run against AWS or the EVE-NG lab.
