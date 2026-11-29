# ---------- VPCs, subnets, route tables ----------
#
# Each VPC gets:
#   private subnets  /24  one per AZ   workloads
#   tgw subnets      /28  one per AZ   TGW attachment ENIs only (AWS best practice)
#   public subnets   /24  one per AZ   only when vpc.public = true
data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  azs = slice(data.aws_availability_zones.available.names, 0, var.az_count)

  shared_vpc = one([for k, v in var.vpcs : k if v.segment == "shared"])

  subnets = merge([
    for vpc_name, vpc in var.vpcs : merge(
      { for i, az in local.azs : "${vpc_name}-private-${az}" => {
        vpc = vpc_name, az = az, tier = "private", cidr = cidrsubnet(vpc.cidr, 8, i)
      } },
      { for i, az in local.azs : "${vpc_name}-tgw-${az}" => {
        vpc = vpc_name, az = az, tier = "tgw", cidr = cidrsubnet(vpc.cidr, 12, 4080 + i)
      } },
      vpc.public ? { for i, az in local.azs : "${vpc_name}-public-${az}" => {
        vpc = vpc_name, az = az, tier = "public", cidr = cidrsubnet(vpc.cidr, 8, 100 + i)
      } } : {}
    )
  ]...)

  # Which prefixes each VPC should send to the TGW.
  # Shared reaches everyone; a spoke reaches shared + on-prem (TGW route tables enforce the same).
  tgw_destinations = {
    for name, vpc in var.vpcs : name => concat(
      var.onprem_cidrs,
      vpc.segment == "shared"
      ? [for n, v in var.vpcs : v.cidr if n != name]
      : [var.vpcs[local.shared_vpc].cidr]
    )
  }

  # One route table per VPC per tier that exists in that VPC
  route_tables = merge([
    for name, vpc in var.vpcs : {
      for tier in(vpc.public ? ["private", "public"] : ["private"]) :
      "${name}-${tier}" => { vpc = name, tier = tier }
    }
  ]...)

  tgw_routes = merge([
    for rt_key, rt in local.route_tables : {
      for dest in local.tgw_destinations[rt.vpc] : "${rt_key}|${dest}" => { rt = rt_key, dest = dest }
    }
  ]...)
}

resource "aws_vpc" "this" {
  for_each             = var.vpcs
  cidr_block           = each.value.cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "${var.project}-${each.key}" }
}

resource "aws_subnet" "this" {
  for_each                = local.subnets
  vpc_id                  = aws_vpc.this[each.value.vpc].id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = false
  tags                    = { Name = "${var.project}-${each.key}", Tier = each.value.tier }
}

resource "aws_internet_gateway" "this" {
  for_each = { for k, v in var.vpcs : k => v if v.public }
  vpc_id   = aws_vpc.this[each.key].id
  tags     = { Name = "${var.project}-${each.key}-igw" }
}

resource "aws_route_table" "this" {
  for_each = local.route_tables
  vpc_id   = aws_vpc.this[each.value.vpc].id
  tags     = { Name = "${var.project}-${each.key}-rt" }
}

resource "aws_route_table_association" "this" {
  for_each  = local.subnets
  subnet_id = aws_subnet.this[each.key].id
  # tgw subnets share the private route table
  route_table_id = aws_route_table.this["${each.value.vpc}-${each.value.tier == "public" ? "public" : "private"}"].id
}

resource "aws_route" "default_igw" {
  for_each               = aws_internet_gateway.this
  route_table_id         = aws_route_table.this["${each.key}-public"].id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = each.value.id
}

resource "aws_route" "to_tgw" {
  for_each               = local.tgw_routes
  route_table_id         = aws_route_table.this[each.value.rt].id
  destination_cidr_block = each.value.dest
  transit_gateway_id     = aws_ec2_transit_gateway.this.id
  depends_on             = [aws_ec2_transit_gateway_vpc_attachment.this]
}
