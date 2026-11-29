# Cost

**Estimate only**, based on ap-southeast-1 on-demand prices as I understand them. Check
the AWS Pricing Calculator before relying on it.

| Item | Unit price (approx) | Lab qty | Per hour |
|---|---|---|---|
| Transit Gateway attachment | 0.07 / attachment-hour | 4 (3 VPCs + VPN) | 0.28 |
| Site-to-Site VPN connection | 0.05 / connection-hour | 1 | 0.05 |
| EC2 t3.medium (monitoring) | ~0.053 / hour | 1 | 0.053 |
| EC2 t3.nano (test hosts) | ~0.0066 / hour | 2 | 0.013 |
| Public IPv4 address | 0.005 / hour | 1 | 0.005 |
| EBS gp3, S3, CloudWatch Logs, TGW data | cents per month at lab volume | | ~0.01 |
| **Total** | | | **about USD 0.41 / hour** |

| Usage | Approx cost |
|---|---|
| One 4-hour lab session | USD 1.60 |
| Left running for a month | about USD 300 |

So: build, test, screenshot, `make down`. The Terraform rebuild is what makes this cheap.

Ways to cut it further: `create_test_hosts = false` (saves 0.013/h), drop `app-dev` from
`var.vpcs` (saves one attachment, 0.07/h). `enable_resolver_inbound = true` adds about
0.25/h, so it is off by default.
