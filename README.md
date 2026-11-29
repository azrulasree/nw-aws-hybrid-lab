# nw-aws-hybrid-lab

[![ci](https://github.com/azrulasree/nw-aws-hybrid-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/azrulasree/nw-aws-hybrid-lab/actions/workflows/ci.yml)

A hybrid cloud network built entirely from code: an on-prem EVE-NG / Proxmox lab (Cisco IOS-XE
and Huawei VRP) connected to AWS over redundant IPsec tunnels with BGP, routed through a
Transit Gateway to segmented VPCs, monitored by Zabbix and Grafana with Telegram alerts, with
configs backed up nightly to versioned S3.

> Personal lab. No customer or employer configuration, hostnames or addressing anywhere.
> All IPs are placeholders (RFC 1918 / RFC 5737) and no secrets are committed.

## In 30 seconds

| What | Where to look |
|---|---|
| AWS network in Terraform: 3 VPCs, Transit Gateway with prod/dev isolation, site-to-site VPN with BGP, Route 53 private zone, versioned S3, monitoring EC2. Tested with `terraform test` (mocked AWS) | [`terraform/`](terraform/) |
| Multi-vendor device config from Jinja2: Cisco IOS-XE (IKEv2 VTIs, eBGP with prefix filters) and Huawei VRP (iBGP, SNMPv3) | [`ansible/templates/`](ansible/templates/), rendered output in [`docs/rendered-configs/`](docs/rendered-configs/) |
| Gated changes: pre-check, backup, push, post-check, fail on regression | [`ansible/playbooks/change.yml`](ansible/playbooks/change.yml), [`python/netcheck/`](python/netcheck/) |
| What a failed change looks like (tunnel lost, run fails) | [`docs/examples/report.html`](docs/examples/report.html) |
| Zabbix + Grafana in Docker, configured by API at boot, BGP / IPsec / CloudWatch tunnel alerts to Telegram | [`monitoring/`](monitoring/) |
| Design, routing, security and trade-offs | [`docs/architecture.md`](docs/architecture.md) |

## Architecture

```mermaid
flowchart LR
  subgraph onprem["On-prem: EVE-NG on Proxmox, AS 65010"]
    core["core-ce1<br/>Huawei VRP"]
    edge["edge-csr1<br/>Cisco IOS-XE"]
    core -- "iBGP" --- edge
  end
  subgraph aws["AWS ap-southeast-1"]
    tgw{{"Transit Gateway<br/>AS 64512"}}
    subgraph shared["VPC shared 10.100.0.0/16"]
      mon["Zabbix + Grafana<br/>Docker on EC2"]
    end
    prod["VPC app-prod<br/>10.110.0.0/16"]
    dev["VPC app-dev<br/>10.120.0.0/16"]
    s3[("S3 backups<br/>versioned")]
    r53["Route 53<br/>lab.internal"]
  end
  tg(["Telegram"])
  edge == "IPsec x2 + eBGP, ECMP" ==> tgw
  tgw --- shared
  tgw --- prod
  tgw --- dev
  mon -. "SNMPv3 / SSH over VPN" .-> edge
  mon -- nightly --> s3
  mon -- alerts --> tg
```

- **Two active tunnels.** Both AWS tunnels carry traffic (TGW ECMP + `maximum-paths 2`); losing
  one costs a path, not the connection.
- **Segmentation.** Two TGW route tables: spokes (prod, dev) reach shared services and on-prem but
  never each other. Enforced in TGW and VPC route tables, and asserted in `terraform test`.
- **Nothing exposed.** No inbound internet rules anywhere. UIs are reached through SSM port
  forwarding. No AWS access keys: the monitoring host uses an instance role.
- **No secrets in git or state.** SSM Parameter Store on EC2, Ansible Vault on the control node.

More in [docs/architecture.md](docs/architecture.md) and [docs/ip-plan.md](docs/ip-plan.md).

## What is automated

| Task | Tool | Command |
|---|---|---|
| Build / destroy all of AWS | Terraform | `make up` / `make down` |
| Timed rebuild from nothing | Terraform | `make rebuild` (logs to [build-log.md](docs/build-log.md)) |
| Base device config (NTP, logging, SNMPv3) | Ansible + Jinja2 | `make base` |
| VPN + BGP on both vendors, wait for sessions | Ansible + Jinja2 | `make vpn` |
| Gated change with pre/post checks | Ansible + Python | `make change ID=CHG-1 SCOPE=vpn_bgp` |
| Monitoring stack incl. hosts, templates, alerting | Docker Compose + API bootstrap | automatic at EC2 boot |
| Config backup to versioned S3 | Python on EC2 (systemd timer) / Ansible | nightly at 02:00, or `make backup` |
| Lint and offline tests | CI | `make test`, `make lint`, every push |

## Results

Measured on the live lab. Filled in from [build-log.md](docs/build-log.md) and
[images/](docs/images/) after each run.

| Check | Result |
|---|---|
| Full AWS rebuild (`make rebuild`) | target ~15 min, measured: _pending first live run_ |
| Both tunnels up, BGP established, 3 prefixes per session | _screenshot pending_ |
| app-prod cannot reach app-dev | _screenshot pending_ |
| Tunnel shut: Zabbix + Grafana alerts in Telegram | _screenshot pending_ |
| Failed change caught by post-check | example from fixtures: [report.html](docs/examples/report.html) |

Verified offline today: `terraform validate` and `terraform test` (mocked AWS), ansible-lint
(production profile), playbook syntax checks, 20 Python tests, and the Zabbix + Grafana stack
running in Docker with the bootstrap configuring it end to end.

## Run it yourself

Full steps, verification and troubleshooting: [docs/runbook.md](docs/runbook.md).

```bash
./scripts/create_ssm_params.sh                 # once: secrets for the monitoring host
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
make init && make up                           # AWS side, about 15 minutes
cp ansible/inventory.example.yml ansible/inventory.yml
cp ansible/vault.example.yml ansible/group_vars/all/vault.yml && ansible-vault encrypt ansible/group_vars/all/vault.yml
cd ansible && ansible-playbook playbooks/site.yml --ask-vault-pass
...
make down                                      # stop paying
```

**Cost:** about USD 0.41 per hour while it is up, mostly Transit Gateway attachments. A 4-hour
session is under USD 2. See [docs/cost.md](docs/cost.md).

## Repo map

```
terraform/            AWS: network.tf tgw.tf vpn.tf security.tf dns.tf backup.tf iam.tf monitoring.tf
  tests/              terraform test with mocked AWS provider
  templates/          EC2 user_data (pulls the monitoring bundle, secrets from SSM)
ansible/
  templates/ios_xe/   base.j2, vpn_bgp.j2
  templates/vrp/      base.j2, bgp.j2
  playbooks/          site, base, vpn_bgp, backup_to_s3, change
  filter_plugins/     CIDR helpers (stdlib only)
  tests/              offline template renderer
python/netcheck/      pre/post-change checks: parsers, compare, HTML report (+ tests)
monitoring/           docker-compose: Zabbix, Grafana, bootstrap, config-backup
  zabbix/templates/   BGP4-MIB and Cisco IPsec templates
  grafana/            datasources, dashboard, CloudWatch alert rule
docs/                 architecture, IP plan, runbook, cost, build log, rendered configs, example report
```

## Skills shown

AWS networking (VPC, Transit Gateway route tables, Site-to-Site VPN, Route 53 private zones,
S3, IAM, SSM, CloudWatch) · Terraform incl. `terraform test` · Ansible + Jinja2 · Python
(Netmiko, parsing, pytest) · BGP (eBGP/iBGP, prefix filtering, ECMP) · IKEv2/IPsec ·
Cisco IOS-XE · Huawei VRP · Zabbix (SNMPv3, LLD, API) · Grafana (provisioning, alerting) ·
Docker Compose · GitHub Actions
