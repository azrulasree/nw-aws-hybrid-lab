# ---------- Site-to-Site IPsec VPN, BGP, terminated on the Transit Gateway ----------
resource "aws_customer_gateway" "onprem" {
  bgp_asn    = var.onprem_bgp_asn
  ip_address = var.onprem_public_ip
  type       = "ipsec.1"
  tags       = { Name = "${var.project}-onprem-cgw" }
}

resource "aws_cloudwatch_log_group" "vpn" {
  name              = "/${var.project}/vpn"
  retention_in_days = 7
}

locals {
  # Pin crypto to one strong proposal on both sides, instead of AWS's wide default list.
  # The IOS-XE template (ansible/templates/ios_xe/vpn_bgp.j2) uses exactly these.
  ike = {
    versions       = ["ikev2"]
    p1_encryption  = ["AES256"]
    p1_integrity   = ["SHA2-256"]
    p1_dh          = [14]
    p1_lifetime    = 28800
    p2_encryption  = ["AES256"]
    p2_integrity   = ["SHA2-256"]
    p2_dh          = [14]
    p2_lifetime    = 3600
    dpd_action     = "restart"
    startup_action = "add" # on-prem initiates; AWS waits
  }
}

resource "aws_vpn_connection" "onprem" {
  customer_gateway_id = aws_customer_gateway.onprem.id
  transit_gateway_id  = aws_ec2_transit_gateway.this.id
  type                = "ipsec.1"
  static_routes_only  = false # BGP

  tunnel1_inside_cidr                  = var.vpn_tunnel_inside_cidrs[0]
  tunnel1_ike_versions                 = local.ike.versions
  tunnel1_phase1_encryption_algorithms = local.ike.p1_encryption
  tunnel1_phase1_integrity_algorithms  = local.ike.p1_integrity
  tunnel1_phase1_dh_group_numbers      = local.ike.p1_dh
  tunnel1_phase1_lifetime_seconds      = local.ike.p1_lifetime
  tunnel1_phase2_encryption_algorithms = local.ike.p2_encryption
  tunnel1_phase2_integrity_algorithms  = local.ike.p2_integrity
  tunnel1_phase2_dh_group_numbers      = local.ike.p2_dh
  tunnel1_phase2_lifetime_seconds      = local.ike.p2_lifetime
  tunnel1_dpd_timeout_action           = local.ike.dpd_action
  tunnel1_startup_action               = local.ike.startup_action
  tunnel1_log_options {
    cloudwatch_log_options {
      log_enabled       = true
      log_group_arn     = aws_cloudwatch_log_group.vpn.arn
      log_output_format = "json"
    }
  }

  tunnel2_inside_cidr                  = var.vpn_tunnel_inside_cidrs[1]
  tunnel2_ike_versions                 = local.ike.versions
  tunnel2_phase1_encryption_algorithms = local.ike.p1_encryption
  tunnel2_phase1_integrity_algorithms  = local.ike.p1_integrity
  tunnel2_phase1_dh_group_numbers      = local.ike.p1_dh
  tunnel2_phase1_lifetime_seconds      = local.ike.p1_lifetime
  tunnel2_phase2_encryption_algorithms = local.ike.p2_encryption
  tunnel2_phase2_integrity_algorithms  = local.ike.p2_integrity
  tunnel2_phase2_dh_group_numbers      = local.ike.p2_dh
  tunnel2_phase2_lifetime_seconds      = local.ike.p2_lifetime
  tunnel2_dpd_timeout_action           = local.ike.dpd_action
  tunnel2_startup_action               = local.ike.startup_action
  tunnel2_log_options {
    cloudwatch_log_options {
      log_enabled       = true
      log_group_arn     = aws_cloudwatch_log_group.vpn.arn
      log_output_format = "json"
    }
  }

  tags = { Name = "${var.project}-onprem-vpn" }
}
