# Runs with `terraform test`. The AWS provider is mocked, so no account or credentials
# are needed: this checks the routing and segmentation logic, not AWS itself.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-southeast-1a", "ap-southeast-1b", "ap-southeast-1c"] }
  }
  mock_data "aws_ssm_parameter" {
    defaults = { value = "ami-0123456789abcdef0" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
}

variables {
  onprem_public_ip   = "203.0.113.10"
  backup_bucket_name = "nw-lab-test-bucket"
}

run "build_lab" {
  command = apply

  # --- subnets ---
  assert {
    condition     = length([for s in values(local.subnets) : s if s.tier == "tgw"]) == 6
    error_message = "Expected one /28 TGW subnet per AZ per VPC (3 VPCs x 2 AZs)."
  }
  assert {
    condition     = aws_subnet.this["shared-tgw-ap-southeast-1a"].cidr_block == "10.100.255.0/28"
    error_message = "TGW subnet should be carved from the top of the VPC range."
  }
  assert {
    condition     = length([for s in values(local.subnets) : s if s.tier == "public"]) == 2
    error_message = "Only the shared VPC should have public subnets."
  }

  # --- VPC route tables: spokes must not route to each other ---
  assert {
    condition     = !contains(keys(local.tgw_routes), "app-prod-private|10.120.0.0/16")
    error_message = "app-prod must not have a route to app-dev."
  }
  assert {
    condition     = contains(keys(local.tgw_routes), "app-prod-private|10.100.0.0/16") && contains(keys(local.tgw_routes), "app-prod-private|172.16.0.0/16")
    error_message = "Spokes need routes to shared and on-prem."
  }
  assert {
    condition     = contains(keys(local.tgw_routes), "shared-public|10.110.0.0/16") && contains(keys(local.tgw_routes), "shared-public|10.120.0.0/16")
    error_message = "Shared VPC must reach every spoke."
  }

  # --- TGW segmentation ---
  assert {
    condition     = aws_ec2_transit_gateway.this.default_route_table_association == "disable"
    error_message = "Default TGW route table must be off, segmentation depends on it."
  }
  assert {
    condition     = aws_ec2_transit_gateway_route_table_association.vpc["app-dev"].transit_gateway_route_table_id == aws_ec2_transit_gateway_route_table.this["spoke"].id
    error_message = "Spoke VPCs must be associated with the spoke route table."
  }
  assert {
    condition     = aws_ec2_transit_gateway_route_table_propagation.shared_to_spoke.transit_gateway_attachment_id == aws_ec2_transit_gateway_vpc_attachment.this["shared"].id
    error_message = "Only the shared VPC propagates into the spoke route table."
  }

  # --- VPN ---
  assert {
    condition     = aws_vpn_connection.onprem.static_routes_only == false
    error_message = "VPN must use BGP."
  }
  assert {
    condition     = aws_vpn_connection.onprem.tunnel1_inside_cidr == "169.254.10.0/30" && aws_vpn_connection.onprem.tunnel2_inside_cidr == "169.254.10.4/30"
    error_message = "Tunnel inside CIDRs must be fixed so device templates are predictable."
  }

  # --- Monitoring + backups ---
  assert {
    condition     = aws_instance.monitoring.private_ip == "10.100.100.10"
    error_message = "Monitoring host should have a fixed IP (device SNMP ACLs allow it)."
  }
  assert {
    condition     = aws_instance.monitoring.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be enforced."
  }
  assert {
    condition     = aws_s3_bucket_versioning.backups.versioning_configuration[0].status == "Enabled"
    error_message = "Backup bucket must be versioned."
  }
  assert {
    condition     = length(aws_route53_record.onprem_devices) == 2
    error_message = "Each on-prem device should get a lab.internal record."
  }
}

run "no_test_hosts" {
  command = plan
  variables {
    create_test_hosts = false
  }
  assert {
    condition     = length(aws_instance.test) == 0
    error_message = "create_test_hosts = false should create no test instances."
  }
}
