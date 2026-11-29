# IP plan

All addresses are lab placeholders. Public IPs use the RFC 5737 documentation ranges.

## On-prem (AS 65010)

| Segment | Prefix | Notes |
|---|---|---|
| On-prem aggregate | 172.16.0.0/16 | The only prefix advertised to AWS |
| Lab services | 172.16.0.0/24 | NTP/syslog at 172.16.0.10 |
| Edge to core | 172.16.1.0/30 | edge-csr1 .1, core-ce1 .2, iBGP |
| Core LAN | 172.16.20.0/24 | Behind core-ce1 |
| Loopbacks | 172.16.255.0/24 | edge-csr1 .254, core-ce1 .1 |
| Edge WAN | 192.168.10.0/24 (DHCP) | Home LAN, NAT to 203.0.113.10 |

## AWS (TGW AS 64512)

Per VPC: private /24 per AZ at `x.x.0.0`, `x.x.1.0`; public /24 per AZ at `x.x.100.0`
(shared only); TGW attachment /28 per AZ at `x.x.255.0`, `x.x.255.16`.

| VPC | CIDR | Segment | Notable addresses |
|---|---|---|---|
| shared | 10.100.0.0/16 | shared | monitoring host 10.100.100.10 (fixed) |
| app-prod | 10.110.0.0/16 | spoke | test host in 10.110.0.0/24 |
| app-dev | 10.120.0.0/16 | spoke | test host in 10.120.0.0/24 |

## VPN

| Tunnel | Inside CIDR | AWS (TGW) | On-prem (edge) | Outside (AWS) |
|---|---|---|---|---|
| 1 | 169.254.10.0/30 | 169.254.10.1 | 169.254.10.2 | assigned by AWS |
| 2 | 169.254.10.4/30 | 169.254.10.5 | 169.254.10.6 | assigned by AWS |

## DNS: lab.internal

| Name | Points to |
|---|---|
| monitoring / zabbix / grafana | 10.100.100.10 |
| test.app-prod, test.app-dev | test host private IPs |
| edge-csr1, core-ce1 | 172.16.1.1, 172.16.1.2 |
