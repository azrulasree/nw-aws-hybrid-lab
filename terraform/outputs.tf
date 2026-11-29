output "tgw_id" {
  value = aws_ec2_transit_gateway.this.id
}

output "vpc_ids" {
  value = { for k, v in aws_vpc.this : k => v.id }
}

output "vpn_connection_id" {
  value = aws_vpn_connection.onprem.id
}

output "vpn_tunnels" {
  description = "Consumed by Ansible (ansible/aws_vpn.json) to build the on-prem side. Contains the PSKs."
  sensitive   = true
  value = {
    aws_asn = var.tgw_bgp_asn
    tunnel1 = {
      outside_ip    = aws_vpn_connection.onprem.tunnel1_address
      psk           = aws_vpn_connection.onprem.tunnel1_preshared_key
      inside_cidr   = var.vpn_tunnel_inside_cidrs[0]
      inside_cgw_ip = aws_vpn_connection.onprem.tunnel1_cgw_inside_address
      inside_aws_ip = aws_vpn_connection.onprem.tunnel1_vgw_inside_address
    }
    tunnel2 = {
      outside_ip    = aws_vpn_connection.onprem.tunnel2_address
      psk           = aws_vpn_connection.onprem.tunnel2_preshared_key
      inside_cidr   = var.vpn_tunnel_inside_cidrs[1]
      inside_cgw_ip = aws_vpn_connection.onprem.tunnel2_cgw_inside_address
      inside_aws_ip = aws_vpn_connection.onprem.tunnel2_vgw_inside_address
    }
  }
}

output "aws_prefixes" {
  description = "VPC CIDRs on-prem should learn over BGP"
  value       = { for k, v in var.vpcs : k => v.cidr }
}

output "monitoring" {
  value = {
    instance_id = aws_instance.monitoring.id
    private_ip  = aws_instance.monitoring.private_ip
    fqdn        = aws_route53_record.monitoring.fqdn
    grafana_tunnel = join(" ", [
      "aws ssm start-session --region ${var.region} --target ${aws_instance.monitoring.id}",
      "--document-name AWS-StartPortForwardingSession",
      "--parameters '{\"portNumber\":[\"3000\"],\"localPortNumber\":[\"3000\"]}'",
    ])
    zabbix_tunnel = join(" ", [
      "aws ssm start-session --region ${var.region} --target ${aws_instance.monitoring.id}",
      "--document-name AWS-StartPortForwardingSession",
      "--parameters '{\"portNumber\":[\"8080\"],\"localPortNumber\":[\"8080\"]}'",
    ])
  }
}

output "test_hosts" {
  value = { for k, v in aws_instance.test : k => { ip = v.private_ip, fqdn = aws_route53_record.test_hosts[k].fqdn } }
}

output "private_zone_id" {
  value = aws_route53_zone.private.zone_id
}

output "resolver_inbound_ips" {
  value = var.enable_resolver_inbound ? [for ip in aws_route53_resolver_endpoint.inbound[0].ip_address : ip.ip] : []
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.bucket
}
