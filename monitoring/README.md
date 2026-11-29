# Monitoring stack

Zabbix 7.0 LTS + Grafana 11 in Docker Compose, running on the monitoring EC2 host in the
shared VPC. Terraform zips this folder, uploads it to S3, and the instance starts it at boot
(`terraform/templates/monitoring_user_data.sh.tftpl`).

| Service | What it does |
|---|---|
| `postgres` | Zabbix database |
| `zabbix-server` | Polls the on-prem devices over the VPN with SNMPv3 |
| `zabbix-web` | Zabbix UI and API, `127.0.0.1:8080` |
| `zabbix-agent` | Monitors the monitoring host itself |
| `grafana` | Dashboards: Zabbix (device side) + CloudWatch (AWS side), `127.0.0.1:3000` |
| `bootstrap` | One-shot. Configures Zabbix hosts/templates/Telegram and the Grafana Telegram contact point through their APIs |
| `config-backup` | Not started by `up`. Run nightly by a systemd timer: pulls configs over SSH, writes to versioned S3 |

## What gets monitored and alerted

| Signal | Source | Alert |
|---|---|---|
| BGP peer state (every peer, both vendors) | Zabbix, BGP4-MIB (`zabbix/templates/bgp_peers_snmp.yaml`) | High: peer not Established. Warning: peer flapped in last 10 min |
| IPsec tunnels up on the Cisco edge | Zabbix, CISCO-IPSEC-FLOW-MONITOR-MIB (`cisco_ipsec_snmp.yaml`) | High: fewer than 2 tunnels |
| Interfaces, CPU, memory, ICMP | Zabbix built-in `Cisco IOS by SNMP` / `Huawei VRP by SNMP` | Built-in triggers |
| AWS tunnel state | Grafana, CloudWatch `AWS/VPN TunnelState` | AWS VPN tunnel down for 3 min |

Both alert paths go to the same Telegram chat.

## Run it locally (no AWS)

```bash
cp .env.example .env
cp devices.example.json devices.json
docker compose up -d
# Zabbix http://localhost:8080 (Admin / ZABBIX_ADMIN_PASSWORD), Grafana http://localhost:3000
```

CloudWatch panels stay empty without AWS credentials, and devices show as unreachable
unless you point `devices.json` at real lab routers. Everything else works.

## Reach the UIs on EC2

No ports are open to the internet. Use Session Manager port forwarding, the exact commands
are in `terraform output monitoring`:

```bash
aws ssm start-session --target <instance-id> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
```

## Things learned building this

- Zabbix 7.0 template import needs real UUIDv4 values, not any 32 hex characters.
- The vendor SNMP templates already contain `icmpping`, so linking `ICMP Ping` as well fails.
- Zabbix password policy rejects an Admin password that contains "Zabbix" or "Admin".
- Grafana file provisioning turns a numeric Telegram chat ID from an env var into a number and
  then refuses to start, so the contact point is created through the API instead.
