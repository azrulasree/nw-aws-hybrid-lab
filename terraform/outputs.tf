output "tgw_id" {
  value = aws_ec2_transit_gateway.this.id
}

output "vpc_ids" {
  value = { for k, v in aws_vpc.this : k => v.id }
}

output "vpn_tunnels" {
  description = "Feed into Ansible to build the on-prem side"
  sensitive   = true
  value = {
    tunnel1 = {
      outside_ip    = aws_vpn_connection.onprem.tunnel1_address
      psk           = aws_vpn_connection.onprem.tunnel1_preshared_key
      inside_cgw_ip = aws_vpn_connection.onprem.tunnel1_cgw_inside_address
      inside_aws_ip = aws_vpn_connection.onprem.tunnel1_vgw_inside_address
    }
    tunnel2 = {
      outside_ip    = aws_vpn_connection.onprem.tunnel2_address
      psk           = aws_vpn_connection.onprem.tunnel2_preshared_key
      inside_cgw_ip = aws_vpn_connection.onprem.tunnel2_cgw_inside_address
      inside_aws_ip = aws_vpn_connection.onprem.tunnel2_vgw_inside_address
    }
    aws_asn = var.tgw_bgp_asn
  }
}

output "private_zone_id" {
  value = aws_route53_zone.private.zone_id
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.bucket
}
