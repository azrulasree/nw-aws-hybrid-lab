# Runbook

Everything from an empty AWS account to a working hybrid lab, then how to change it and tear
it down. Commands assume you are in the repo root.

## 0. Prerequisites

| Where | What |
|---|---|
| Laptop / control node | Terraform >= 1.6, AWS CLI v2 + Session Manager plugin, Python 3.11+, `pip install ansible-core netmiko pyyaml jinja2`, `ansible-galaxy collection install -r ansible/requirements.yml` |
| AWS | An account and a profile with admin rights for the build (`aws sts get-caller-identity` works) |
| On-prem | EVE-NG on Proxmox with a Cisco C8000v/CSR1000v (IOS-XE 17.x) and a Huawei CE (VRP V8). The edge needs a default route to the internet and UDP 500/4500 out. |

## 1. Secrets (once per account)

```bash
./scripts/create_ssm_params.sh
```

Creates SecureString parameters under `/nw-lab/` that the monitoring host reads at boot:
database, Zabbix and Grafana passwords, device SSH credentials, SNMPv3 passphrases, and the
Telegram bot token + chat ID. The Zabbix Admin password must be 8+ characters and must not
contain "zabbix" or "admin" (Zabbix password policy).

Telegram: create a bot with @BotFather, add it to a group, send a message, then read the chat
ID from `https://api.telegram.org/bot<token>/getUpdates`.

## 2. Build AWS

```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars   # set onprem_public_ip, bucket name
make init
make plan
make up          # terraform apply + writes ansible/aws_vpn.json (has the PSKs, git-ignored)
```

To measure the rebuild time for the README: `make rebuild` (destroy + apply, timed, appended
to `docs/build-log.md`).

## 3. Configure the devices

```bash
cp ansible/inventory.example.yml ansible/inventory.yml          # your lab IPs
cp ansible/vault.example.yml ansible/group_vars/all/vault.yml   # SSH + SNMP secrets
ansible-vault encrypt ansible/group_vars/all/vault.yml

cd ansible
ansible-playbook playbooks/site.yml --check --diff --ask-vault-pass   # dry run first
ansible-playbook playbooks/site.yml --ask-vault-pass
```

`site.yml` pushes base config (NTP, logging, SNMPv3 limited to the monitoring host) and then
the VPN + BGP config, and waits for both AWS BGP sessions and the iBGP session to be
Established.

## 4. Verify

```bash
# On the edge
show crypto ikev2 sa                  # 2 x READY
show bgp ipv4 unicast summary         # 169.254.10.1 and .5 with 3 prefixes each
show ip route bgp                     # 10.100/16, 10.110/16, 10.120/16 via both tunnels

# From the core LAN
ping 10.110.0.x                       # app-prod test host (terraform output test_hosts)

# Segmentation: from the app-prod test host (SSM shell), app-dev must NOT answer
aws ssm start-session --target <app-prod test instance id>
ping -c3 <app-dev test host ip>       # expect 100% loss

# Health check
cd python && NETCHECK_USERNAME=... NETCHECK_PASSWORD=... \
  python -m netcheck check --inventory ../ansible/inventory.yml --out-dir ../reports/verify
```

Monitoring (commands are in `terraform output monitoring`):

```bash
aws ssm start-session --target <instance-id> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
# Grafana http://localhost:3000 -> Hybrid Lab dashboard. Same with 8080 for Zabbix.
```

Bootstrap log on the instance: `/var/log/nw-lab-bootstrap.log`, then
`docker compose -f /opt/nw-lab/monitoring/docker-compose.yml logs bootstrap`.

## 5. Make a change

```bash
cd ansible
ansible-playbook playbooks/change.yml -e change_id=CHG-0001 -e change_scope=vpn_bgp --ask-vault-pass
```

Runs pre-check, backup, push, post-check. The run fails if the post-check finds a regression,
and the report is at `reports/CHG-0001/report.html`.

Rollback:
- IOS-XE: `configure replace flash:<backup>.cfg` from the local copy in `backups/`, or
- download the previous S3 version:
  `aws s3api list-object-versions --bucket <bucket> --prefix configs/edge-csr1.cfg`
  then `aws s3api get-object --version-id <id> ...`

## 6. Test alerting

Shut one tunnel on the edge (`interface Tunnel2`, `shutdown`). Within a few minutes Telegram
should get: Zabbix "Only 1 of 2 AWS VPN tunnels are up", Zabbix "BGP peer 169.254.10.5 ... is
not Established", and Grafana "AWS VPN tunnel down". `no shutdown` sends the recoveries.
Screenshot all of it for the README.

## 7. Tear down

```bash
make down
```

The SSM parameters stay (free) for next time. The backup bucket is deleted with the rest
(`force_destroy = true`); set it to false in `terraform/backup.tf` to keep backups.

## Troubleshooting

| Symptom | Check |
|---|---|
| IKE never comes up | CloudWatch Logs `/nw-lab/vpn`. "AUTHENTICATION_FAILED": PSK or `identity local address` (behind NAT). "NO_PROPOSAL_CHOSEN": crypto mismatch, see terraform/vpn.tf |
| IKE up, BGP Idle/Active | Inside IPs on the tunnel interfaces; `show bgp neighbors 169.254.10.1`; AS numbers (AWS side 64512) |
| BGP up, no traffic | `show ip route 10.110.0.0`; TGW route tables in the console; VPC route tables point on-prem CIDRs at the TGW |
| app-prod can reach app-dev | Should be impossible; check `terraform test` and that the default TGW route table is disabled |
| Zabbix hosts red | SNMP ACL allows 10.100.100.10, SNMPv3 passphrases match SSM, the edge advertises 172.16.0.0/16 |
| Grafana CloudWatch empty | Instance role attached; IMDS hop limit is 2 (containers need it) |
| No Telegram messages | Zabbix: Administration > Media types > Telegram > Test. Grafana: Alerting > Contact points > telegram > Test |
