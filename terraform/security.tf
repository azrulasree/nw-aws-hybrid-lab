# ---------- Security groups ----------
# Nothing is open to the internet. Admin access to the monitoring host is through
# SSM Session Manager (port forwarding for Grafana / Zabbix web), so there is no SSH rule.
resource "aws_security_group" "monitoring" {
  name        = "${var.project}-monitoring"
  description = "Zabbix + Grafana host"
  vpc_id      = aws_vpc.this[local.shared_vpc].id
  tags        = { Name = "${var.project}-monitoring" }
}

resource "aws_vpc_security_group_ingress_rule" "monitoring_zabbix_active" {
  for_each          = toset(var.onprem_cidrs)
  security_group_id = aws_security_group.monitoring.id
  description       = "Zabbix active agents / proxies on-prem"
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 10051
  to_port           = 10051
}

resource "aws_vpc_security_group_ingress_rule" "monitoring_icmp" {
  for_each          = toset(concat(var.onprem_cidrs, [for v in var.vpcs : v.cidr]))
  security_group_id = aws_security_group.monitoring.id
  description       = "Ping from lab"
  cidr_ipv4         = each.value
  ip_protocol       = "icmp"
  from_port         = -1
  to_port           = -1
}

resource "aws_vpc_security_group_egress_rule" "monitoring_all" {
  security_group_id = aws_security_group.monitoring.id
  description       = "SNMP/SSH to devices over the VPN, HTTPS to Telegram, SSM, S3, image pulls"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_security_group" "test_host" {
  for_each    = { for k, v in var.vpcs : k => v if v.segment == "spoke" && var.create_test_hosts }
  name        = "${var.project}-${each.key}-test"
  description = "Ping/SSH target for reachability tests"
  vpc_id      = aws_vpc.this[each.key].id
  tags        = { Name = "${var.project}-${each.key}-test" }
}

locals {
  # Spokes accept traffic from on-prem and the shared VPC only
  test_host_sources = { for pair in setproduct(keys(aws_security_group.test_host), concat(var.onprem_cidrs, [var.vpcs[local.shared_vpc].cidr])) :
    "${pair[0]}|${pair[1]}" => { sg = pair[0], cidr = pair[1] }
  }
}

resource "aws_vpc_security_group_ingress_rule" "test_icmp" {
  for_each          = local.test_host_sources
  security_group_id = aws_security_group.test_host[each.value.sg].id
  cidr_ipv4         = each.value.cidr
  ip_protocol       = "icmp"
  from_port         = -1
  to_port           = -1
}

resource "aws_vpc_security_group_ingress_rule" "test_ssh" {
  for_each          = local.test_host_sources
  security_group_id = aws_security_group.test_host[each.value.sg].id
  cidr_ipv4         = each.value.cidr
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
}

resource "aws_vpc_security_group_egress_rule" "test_all" {
  for_each          = aws_security_group.test_host
  security_group_id = each.value.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_security_group" "resolver" {
  count       = var.enable_resolver_inbound ? 1 : 0
  name        = "${var.project}-resolver-inbound"
  description = "DNS from on-prem to Route 53 Resolver"
  vpc_id      = aws_vpc.this[local.shared_vpc].id
}

resource "aws_vpc_security_group_ingress_rule" "resolver_dns" {
  for_each          = var.enable_resolver_inbound ? { for p in setproduct(var.onprem_cidrs, ["udp", "tcp"]) : "${p[0]}|${p[1]}" => p } : {}
  security_group_id = aws_security_group.resolver[0].id
  cidr_ipv4         = each.value[0]
  ip_protocol       = each.value[1]
  from_port         = 53
  to_port           = 53
}
