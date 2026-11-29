# ---------- Route 53 private hosted zone ----------
resource "aws_route53_zone" "private" {
  name    = var.private_zone_name
  comment = "${var.project} private zone"

  dynamic "vpc" {
    for_each = var.vpcs
    content {
      vpc_id = aws_vpc.this[vpc.key].id
    }
  }
}

resource "aws_route53_record" "monitoring" {
  zone_id = aws_route53_zone.private.zone_id
  name    = "monitoring.${var.private_zone_name}"
  type    = "A"
  ttl     = 300
  records = [aws_instance.monitoring.private_ip]
}

resource "aws_route53_record" "monitoring_aliases" {
  for_each = toset(["zabbix", "grafana"])
  zone_id  = aws_route53_zone.private.zone_id
  name     = "${each.key}.${var.private_zone_name}"
  type     = "CNAME"
  ttl      = 300
  records  = [aws_route53_record.monitoring.fqdn]
}

resource "aws_route53_record" "test_hosts" {
  for_each = aws_instance.test
  zone_id  = aws_route53_zone.private.zone_id
  name     = "test.${each.key}.${var.private_zone_name}"
  type     = "A"
  ttl      = 300
  records  = [each.value.private_ip]
}

# On-prem devices get names too, so Zabbix and the backup job can use FQDNs
resource "aws_route53_record" "onprem_devices" {
  for_each = var.onprem_devices
  zone_id  = aws_route53_zone.private.zone_id
  name     = "${each.key}.${var.private_zone_name}"
  type     = "A"
  ttl      = 300
  records  = [each.value.ip]
}

# Optional: let on-prem resolve lab.internal (configure a conditional forwarder on-prem)
resource "aws_route53_resolver_endpoint" "inbound" {
  count              = var.enable_resolver_inbound ? 1 : 0
  name               = "${var.project}-inbound"
  direction          = "INBOUND"
  security_group_ids = [aws_security_group.resolver[0].id]

  dynamic "ip_address" {
    for_each = local.azs
    content {
      subnet_id = aws_subnet.this["${local.shared_vpc}-private-${ip_address.value}"].id
    }
  }
}
