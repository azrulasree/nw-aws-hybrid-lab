# nw-aws-hybrid-lab

Hybrid cloud network lab: an on-prem EVE-NG / Proxmox environment connected to AWS over site-to-site IPsec VPN with BGP, with the AWS side built entirely in Terraform and the network devices configured with Ansible.

> Personal lab project. No customer or employer configuration, hostnames or IP addressing are used anywhere in this repo.

## Architecture

```
            On-prem lab (EVE-NG / Proxmox)                         AWS (ap-southeast-1)
 ┌───────────────────────────────────────────┐        ┌──────────────────────────────────────────┐
 │  Cisco CSR1000v / C8000v  (AS 65010)       │ IPsec  │  Site-to-Site VPN (2 tunnels, BGP)        │
 │  Huawei CE (VRP) access/core               │◄══════►│            │                              │
 │  Zabbix agent, Ansible control node        │  BGP   │     Transit Gateway (AS 64512)            │
 └───────────────────────────────────────────┘        │       ┌────┴─────┐                        │
                                                      │   VPC-shared   VPC-app                    │
                                                      │   10.100.0.0/16 10.110.0.0/16             │
                                                      │   Zabbix+Grafana (EC2, Docker)            │
                                                      │   Route 53 private zone: lab.internal     │
                                                      │   S3: versioned config backups            │
                                                      └──────────────────────────────────────────┘
```

More detail in [docs/architecture.md](docs/architecture.md).

## What's in here

| Folder | Purpose |
|---|---|
| `terraform/` | VPCs, subnets, Transit Gateway + attachments, customer gateway, VPN with BGP, security groups, Route 53 private zone, versioned S3 backup bucket |
| `ansible/` | Playbooks to configure the on-prem VPN/BGP peer (Cisco IOS-XE, Huawei VRP) from Jinja2 templates, and back up device configs to S3 |
| `python/` | Pre/post-change health check: collects BGP / interface state and renders an HTML report |
| `monitoring/` | Docker Compose for Zabbix + Grafana on EC2 |
| `docs/` | Architecture, IP plan, build log |

## Quick start

```bash
# 1. AWS side
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set your on-prem public IP, region, key pair
terraform init && terraform plan && terraform apply
terraform output -json > ../ansible/aws_vpn.json  # tunnel IPs, PSKs, BGP peers

# 2. On-prem side
cd ../ansible
ansible-playbook -i inventory.example.yml playbooks/vpn_bgp.yml
ansible-playbook -i inventory.example.yml playbooks/backup_to_s3.yml

# 3. Verify
cd ../python
pip install -r requirements.txt
python health_check.py --inventory ../ansible/inventory.example.yml --out report.html
```

Tear down with `terraform destroy` to avoid AWS charges (the VPN connection and Transit Gateway are billed hourly).

## Status

- [x] Repo structure, Terraform for VPC / TGW / VPN / Route 53 / S3
- [x] Ansible VPN + BGP templates (IOS-XE, VRP), S3 backup playbook
- [x] Python health-check report
- [ ] Zabbix templates for tunnel and BGP state + Telegram alerting
- [ ] Build log with screenshots and measured rebuild time

## Skills shown

AWS networking (VPC, Transit Gateway, Site-to-Site VPN, Route 53, S3) · Terraform · Ansible + Jinja2 · Python (Netmiko) · BGP · IPsec · Cisco IOS-XE · Huawei VRP · Zabbix · Grafana · Docker
