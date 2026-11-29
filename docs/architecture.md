# Architecture

## Goals

- Treat the lab like a small production hybrid network: redundant tunnels, dynamic routing,
  segmentation, monitoring and backups, with nothing configured by hand.
- Rebuild the whole AWS side from code in about 15 minutes, and tear it down to zero cost.
- No secrets in git or in Terraform state. No long-lived AWS keys. Nothing open to the internet.

## Topology

```mermaid
flowchart LR
  subgraph onprem["On-prem lab: EVE-NG on Proxmox, AS 65010"]
    core["core-ce1<br/>Huawei CE, VRP V8"]
    edge["edge-csr1<br/>Cisco C8000v, IOS-XE"]
    ctrl["Ansible control node<br/>+ netcheck"]
    core -- "iBGP" --- edge
    ctrl -. SSH .-> edge & core
  end
  subgraph aws["AWS ap-southeast-1"]
    tgw{{"Transit Gateway<br/>AS 64512"}}
    subgraph shared["VPC shared 10.100.0.0/16"]
      mon["EC2 monitoring<br/>Zabbix + Grafana in Docker"]
    end
    subgraph prod["VPC app-prod 10.110.0.0/16"]
      p1["test host"]
    end
    subgraph dev["VPC app-dev 10.120.0.0/16"]
      d1["test host"]
    end
    s3[("S3 config backups<br/>versioned")]
    r53["Route 53 private zone<br/>lab.internal"]
    cw["CloudWatch<br/>AWS/VPN TunnelState"]
  end
  tg(["Telegram"])
  edge == "IPsec tunnel 1, eBGP" ==> tgw
  edge == "IPsec tunnel 2, eBGP" ==> tgw
  tgw --- shared
  tgw --- prod
  tgw --- dev
  mon -. "SNMPv3 + SSH over the VPN" .-> edge
  mon -- "nightly backup" --> s3
  cw --> mon
  mon -- alerts --> tg
```

## Addressing

See [ip-plan.md](ip-plan.md).

## Routing

### On-prem

- `edge-csr1` (Cisco IOS-XE) terminates both AWS tunnels. Each tunnel is a route-based
  IKEv2/IPsec VTI with its own eBGP session to the TGW (inside addresses 169.254.10.0/30 and
  169.254.10.4/30, fixed in Terraform so the device templates are predictable).
- Both tunnels are active: TGW `vpn_ecmp_support = enable` on the AWS side, `maximum-paths 2`
  on the edge.
- The edge advertises one aggregate, `172.16.0.0/16`, backed by a Null0 route so the BGP
  `network` statement always has a RIB entry. It accepts only the three VPC CIDRs from AWS
  (`PL-AWS-TO-ONPREM`), with `maximum-prefix 100` as a guard in case far more than the
  expected three routes ever arrive.
- `core-ce1` (Huawei VRP) peers iBGP with the edge. The edge sets `next-hop-self`, so the core
  learns the AWS prefixes with the edge as next hop and does not need the 169.254 links.

### AWS: Transit Gateway segmentation

The default TGW route table is turned off and replaced with two:

| TGW route table | Associated attachments | Routes propagated from |
|---|---|---|
| `rt-shared` | shared VPC, VPN | every VPC, VPN |
| `rt-spoke` | app-prod, app-dev | shared VPC, VPN |

So:

| From \ To | on-prem | shared | app-prod | app-dev |
|---|---|---|---|---|
| on-prem | | yes | yes | yes |
| shared | yes | | yes | yes |
| app-prod | yes | yes | | **no** |
| app-dev | yes | yes | **no** | |

VPC route tables mirror this (a spoke has no route to the other spoke), so traffic between
spokes is dropped twice. The `terraform test` suite asserts both layers.

Each VPC uses dedicated `/28` subnets for the TGW attachment ENIs, separate from workload
subnets, which is the AWS recommendation so NACLs and route tables can be applied to
workloads without affecting TGW traffic.

### VPN crypto

AWS offers a wide list of proposals by default. Both sides are pinned to one:
IKEv2, AES-256, SHA2-256, DH group 14, phase 1 lifetime 8 h, phase 2 lifetime 1 h, DPD
restart. On-prem initiates (`startup_action = add`). Tunnel logs go to CloudWatch Logs
(`/nw-lab/vpn`, 7-day retention) so IKE failures can be debugged from the AWS side too.

The lab sits behind a home router doing NAT. AWS sees the router's public IP as the customer
gateway, so the IOS-XE IKEv2 profile sets `identity local address <public IP>`, otherwise
AWS rejects the IKE_AUTH because the identity is the private WAN address.

## DNS

Route 53 private hosted zone `lab.internal`, associated with all three VPCs:

- `monitoring.lab.internal` (+ `zabbix.` / `grafana.` CNAMEs)
- `test.app-prod.lab.internal`, `test.app-dev.lab.internal`
- one record per on-prem device, e.g. `edge-csr1.lab.internal`

Optional (`enable_resolver_inbound = true`): a Route 53 Resolver inbound endpoint so on-prem
can resolve `lab.internal` with a conditional forwarder. Off by default because it costs
about USD 0.25 per hour.

## Monitoring

The monitoring host runs Zabbix 7.0 LTS and Grafana 11 in Docker Compose on a t3.medium in the
shared VPC. It polls the devices across the VPN, which also makes it a continuous end-to-end
test of the hybrid path: if routing breaks, monitoring is the first thing to notice.

| What | How | Alert |
|---|---|---|
| BGP peers (both vendors) | Zabbix SNMPv3, BGP4-MIB peer discovery | peer not Established (High), flap in last 10 min (Warning) |
| IPsec tunnels on the edge | Zabbix SNMPv3, CISCO-IPSEC-FLOW-MONITOR-MIB | fewer than 2 IKE tunnels (High) |
| Interfaces, CPU, memory, ICMP | Zabbix built-in Cisco / Huawei SNMP templates | built-in triggers |
| Tunnel state as AWS sees it | Grafana, CloudWatch `AWS/VPN TunnelState` | tunnel down 3 min |

Both alert paths go to one Telegram chat. Device side and AWS side are monitored separately
on purpose: a tunnel can look up on the router while AWS has it down (and the reverse).

Everything is configured from code at boot by the `bootstrap` container through the Zabbix
and Grafana APIs: SNMPv3 hosts, templates, the Telegram media type, the alert action, and the
Grafana contact point. A rebuilt instance comes up fully configured.

Access: the instance has a public IP for outbound traffic only (image pulls, Telegram, AWS
APIs). Its security group has no inbound rule from the internet. The web UIs bind to
127.0.0.1 and are reached with SSM Session Manager port forwarding.

## Config backups

| | Nightly | Before every change |
|---|---|---|
| Runs on | monitoring EC2 host (systemd timer, 02:00 local) | Ansible control node (`change.yml`) |
| AWS credentials | instance role, scoped to `configs/*` | your own AWS profile |
| Device credentials | SSM Parameter Store | Ansible Vault |
| Writes | `s3://<bucket>/configs/<device>.cfg` | same key, plus a local copy |

The bucket is versioned, encrypted, blocks public access and denies non-TLS requests. Old
versions expire after 90 days. The nightly job strips lines that change on their own
(timestamps, `ntp clock-period`) and only uploads when the config really changed, so the list
of S3 versions for a device reads as its change history.

## Change workflow

```mermaid
sequenceDiagram
  participant Op as Engineer
  participant A as Ansible (change.yml)
  participant N as netcheck
  participant D as Devices
  participant S3 as S3
  Op->>A: ansible-playbook change.yml -e change_id=CHG-1
  A->>N: netcheck pre
  N->>D: show bgp / interfaces / ikev2 sa / route summary
  N-->>A: pre.json (baseline)
  A->>D: backup running config
  A->>S3: put configs/<device>.cfg (new version)
  A->>D: push rendered Jinja2 config
  A->>D: wait for BGP Established
  A->>N: netcheck post
  N->>D: same commands
  N-->>A: diff vs pre: CRITICAL / WARNING / INFO, report.html
  A-->>Op: pass, or fail with rollback pointer
```

`netcheck post` fails the run on any CRITICAL finding: a BGP peer that was up and is not, an
interface that went down, a lost IKEv2 SA, or an unreachable device. A prefix count drop
above 20% or a routing table shrinking more than 10% is a WARNING. An example report from a
failed change (tunnel 2 lost) is in [examples/report.html](examples/report.html).

## Security

- Secrets: SSM Parameter Store (EC2) and Ansible Vault (control node). Never in git or in
  Terraform state. The only secret Terraform holds is the VPN PSKs AWS generates, which is
  unavoidable; outputs are marked sensitive and `ansible/aws_vpn.json` is git-ignored.
- IAM: one instance role, least privilege (read its bootstrap bundle, write `configs/*`,
  read its own `/nw-lab/*` parameters, read CloudWatch). No access keys.
- Network: nothing reachable from the internet. Device SNMP and SSH only accept the
  monitoring host's fixed IP. Spokes are isolated from each other.
- EC2: IMDSv2 required, encrypted gp3 volumes.
- CI runs gitleaks on every push.

## Decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| TGW instead of VGW per VPC | One VPN for all VPCs, central segmentation, scales to more VPCs | TGW attachments are billed hourly (largest part of the lab cost) |
| BGP instead of static routes | New VPCs appear on-prem automatically, failover between tunnels in seconds | Needs prefix filtering to be safe |
| Both tunnels active (ECMP) | Uses both tunnels, failover is just losing a path | Asymmetric flows are possible; fine for a lab, worth thinking about with stateful firewalls |
| Monitoring in AWS, not on-prem | Exercises the VPN continuously; survives a lab host reboot | If the VPN is down, Zabbix sees devices as down (CloudWatch still reports from the AWS side) |
| Public IP + SSM instead of NAT gateway / VPC endpoints | About USD 0.005/h instead of 0.06+/h | Instance has a public IP (no inbound rules, IMDSv2) |
| `community.network` for Huawei | Only Ansible module set for VRP | Deprecated upstream, pinned below 6.0; netmiko is the fallback |
| One flat Terraform root, split by file | Easy to read for a lab of this size | Would become modules (network, tgw, vpn, monitoring) for multiple environments |
