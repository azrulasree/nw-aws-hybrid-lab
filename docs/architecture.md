# Architecture

## Design goals
- Treat the lab like a production hybrid network: redundant VPN tunnels, dynamic routing, everything rebuilt from code.
- Keep on-prem and AWS routing in sync with BGP rather than static routes.
- One-command teardown so the lab costs nothing when idle.

## IP plan

| Segment | Prefix | Notes |
|---|---|---|
| On-prem lab | 172.16.0.0/16 | EVE-NG / Proxmox |
| Edge ↔ Huawei core | 172.16.1.0/30 | iBGP AS 65010 |
| VPC-shared | 10.100.0.0/16 | Monitoring, DNS |
| VPC-app | 10.110.0.0/16 | Test workloads |
| VPN inside tunnels | 169.254.x.x/30 | Assigned by AWS |

## Routing

```mermaid
flowchart LR
  CE[Huawei CE core<br/>AS 65010] -- iBGP --> CSR[IOS-XE edge<br/>AS 65010]
  CSR -- eBGP tunnel 1 --> TGW[Transit Gateway<br/>AS 64512]
  CSR -- eBGP tunnel 2 --> TGW
  TGW --> V1[VPC-shared]
  TGW --> V2[VPC-app]
```

- Both tunnels are active (TGW `vpn_ecmp_support`, IOS-XE `maximum-paths 2`).
- TGW default route table propagates VPN routes to both VPCs; VPC route tables point on-prem and inter-VPC prefixes at the TGW.
- Route 53 private zone `lab.internal` is associated with both VPCs.

## Operations
- `ansible/playbooks/backup_to_s3.yml` runs nightly; S3 versioning keeps history and old versions expire after 90 days.
- `python/health_check.py` runs before and after every change; a non-zero exit code means something is down.
- Zabbix polls tunnel and BGP state; Grafana dashboards sit on top of Zabbix.

## Build log
_Add dated notes and screenshots here as you build: what broke, how you fixed it, measured rebuild time._
