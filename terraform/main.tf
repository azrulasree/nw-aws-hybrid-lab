# ---------- VPCs and private subnets ----------
locals {
  subnets = merge([
    for vpc_name, vpc in var.vpcs : {
      for idx, az in vpc.azs :
      "${vpc_name}-${az}" => {
        vpc  = vpc_name
        az   = az
        cidr = cidrsubnet(vpc.cidr, 8, idx)
      }
    }
  ]...)
}

resource "aws_vpc" "this" {
  for_each             = var.vpcs
  cidr_block           = each.value.cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "lab-${each.key}" }
}

resource "aws_subnet" "private" {
  for_each          = local.subnets
  vpc_id            = aws_vpc.this[each.value.vpc].id
  cidr_block        = each.value.cidr
  availability_zone = each.value.az
  tags              = { Name = "lab-${each.key}" }
}

resource "aws_route_table" "private" {
  for_each = var.vpcs
  vpc_id   = aws_vpc.this[each.key].id
  tags     = { Name = "lab-${each.key}-rt" }
}

resource "aws_route_table_association" "private" {
  for_each       = local.subnets
  subnet_id      = aws_subnet.private[each.key].id
  route_table_id = aws_route_table.private[each.value.vpc].id
}

# ---------- Transit Gateway ----------
resource "aws_ec2_transit_gateway" "this" {
  description                     = "lab-tgw"
  amazon_side_asn                 = var.tgw_bgp_asn
  default_route_table_association = "enable"
  default_route_table_propagation = "enable"
  dns_support                     = "enable"
  vpn_ecmp_support                = "enable"
  tags                            = { Name = "lab-tgw" }
}

resource "aws_ec2_transit_gateway_vpc_attachment" "this" {
  for_each           = var.vpcs
  transit_gateway_id = aws_ec2_transit_gateway.this.id
  vpc_id             = aws_vpc.this[each.key].id
  subnet_ids = [
    for k, s in local.subnets : aws_subnet.private[k].id if s.vpc == each.key
  ]
  tags = { Name = "lab-tgw-${each.key}" }
}

# Route on-prem and inter-VPC traffic via the TGW
resource "aws_route" "to_tgw" {
  for_each = {
    for pair in setproduct(keys(var.vpcs), concat(var.onprem_cidrs, [for v in var.vpcs : v.cidr])) :
    "${pair[0]}|${pair[1]}" => { vpc = pair[0], dest = pair[1] }
    if var.vpcs[pair[0]].cidr != pair[1]
  }
  route_table_id         = aws_route_table.private[each.value.vpc].id
  destination_cidr_block = each.value.dest
  transit_gateway_id     = aws_ec2_transit_gateway.this.id
  depends_on             = [aws_ec2_transit_gateway_vpc_attachment.this]
}

# ---------- Site-to-Site VPN (BGP) ----------
resource "aws_customer_gateway" "onprem" {
  bgp_asn    = var.onprem_bgp_asn
  ip_address = var.onprem_public_ip
  type       = "ipsec.1"
  tags       = { Name = "lab-onprem-cgw" }
}

resource "aws_vpn_connection" "onprem" {
  customer_gateway_id = aws_customer_gateway.onprem.id
  transit_gateway_id  = aws_ec2_transit_gateway.this.id
  type                = "ipsec.1"
  static_routes_only  = false
  tags                = { Name = "lab-onprem-vpn" }
}

# ---------- Security group for monitoring / test hosts ----------
resource "aws_security_group" "lab" {
  for_each    = var.vpcs
  name        = "lab-${each.key}-sg"
  description = "Allow lab and on-prem traffic"
  vpc_id      = aws_vpc.this[each.key].id

  ingress {
    description = "All from lab + on-prem"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = concat(var.onprem_cidrs, [for v in var.vpcs : v.cidr])
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------- Route 53 private hosted zone ----------
resource "aws_route53_zone" "private" {
  name = var.private_zone_name
  dynamic "vpc" {
    for_each = var.vpcs
    content {
      vpc_id = aws_vpc.this[vpc.key].id
    }
  }
}

# ---------- S3 bucket for config backups ----------
resource "aws_s3_bucket" "backups" {
  bucket = var.backup_bucket_name
}

resource "aws_s3_bucket_versioning" "backups" {
  bucket = aws_s3_bucket.backups.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "backups" {
  bucket                  = aws_s3_bucket.backups.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "backups" {
  bucket = aws_s3_bucket.backups.id
  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }
}
