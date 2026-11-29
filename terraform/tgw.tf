# ---------- Transit Gateway with segmented route tables ----------
#
#   rt-shared  associated: shared VPC, VPN     propagated from: every VPC + VPN
#   rt-spoke   associated: spoke VPCs          propagated from: shared VPC + VPN
#
# Result: spokes reach shared services and on-prem, but never each other
# (app-prod cannot talk to app-dev), and on-prem reaches everything.
resource "aws_ec2_transit_gateway" "this" {
  description                     = "${var.project}-tgw"
  amazon_side_asn                 = var.tgw_bgp_asn
  default_route_table_association = "disable"
  default_route_table_propagation = "disable"
  dns_support                     = "enable"
  vpn_ecmp_support                = "enable"
  tags                            = { Name = "${var.project}-tgw" }
}

resource "aws_ec2_transit_gateway_vpc_attachment" "this" {
  for_each           = var.vpcs
  transit_gateway_id = aws_ec2_transit_gateway.this.id
  vpc_id             = aws_vpc.this[each.key].id
  subnet_ids         = [for k, s in local.subnets : aws_subnet.this[k].id if s.vpc == each.key && s.tier == "tgw"]
  dns_support        = "enable"

  transit_gateway_default_route_table_association = false
  transit_gateway_default_route_table_propagation = false

  tags = { Name = "${var.project}-tgw-${each.key}" }
}

resource "aws_ec2_transit_gateway_route_table" "this" {
  for_each           = toset(["shared", "spoke"])
  transit_gateway_id = aws_ec2_transit_gateway.this.id
  tags               = { Name = "${var.project}-tgw-rt-${each.key}" }
}

# --- associations ---
resource "aws_ec2_transit_gateway_route_table_association" "vpc" {
  for_each                       = var.vpcs
  transit_gateway_attachment_id  = aws_ec2_transit_gateway_vpc_attachment.this[each.key].id
  transit_gateway_route_table_id = aws_ec2_transit_gateway_route_table.this[each.value.segment].id
}

resource "aws_ec2_transit_gateway_route_table_association" "vpn" {
  transit_gateway_attachment_id  = aws_vpn_connection.onprem.transit_gateway_attachment_id
  transit_gateway_route_table_id = aws_ec2_transit_gateway_route_table.this["shared"].id
}

# --- propagations ---
# Every VPC propagates into rt-shared (so the shared VPC and on-prem can reach it)
resource "aws_ec2_transit_gateway_route_table_propagation" "vpc_to_shared" {
  for_each                       = var.vpcs
  transit_gateway_attachment_id  = aws_ec2_transit_gateway_vpc_attachment.this[each.key].id
  transit_gateway_route_table_id = aws_ec2_transit_gateway_route_table.this["shared"].id
}

# Only the shared VPC propagates into rt-spoke
resource "aws_ec2_transit_gateway_route_table_propagation" "shared_to_spoke" {
  transit_gateway_attachment_id  = aws_ec2_transit_gateway_vpc_attachment.this[local.shared_vpc].id
  transit_gateway_route_table_id = aws_ec2_transit_gateway_route_table.this["spoke"].id
}

# BGP-learned on-prem routes go into both tables
resource "aws_ec2_transit_gateway_route_table_propagation" "vpn" {
  for_each                       = aws_ec2_transit_gateway_route_table.this
  transit_gateway_attachment_id  = aws_vpn_connection.onprem.transit_gateway_attachment_id
  transit_gateway_route_table_id = each.value.id
}
