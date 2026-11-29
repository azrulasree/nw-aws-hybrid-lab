# ---------- General ----------
variable "project" {
  description = "Name prefix for every resource"
  type        = string
  default     = "nw-lab"
}

variable "region" {
  type    = string
  default = "ap-southeast-1"
}

variable "az_count" {
  description = "How many AZs to spread subnets and TGW attachments across"
  type        = number
  default     = 2
}

# ---------- On-prem ----------
variable "onprem_public_ip" {
  description = "Public IP the on-prem VPN router is seen from (your home/lab NAT address)"
  type        = string
}

variable "onprem_bgp_asn" {
  type    = number
  default = 65010
}

variable "onprem_cidrs" {
  description = "On-prem lab prefixes. Used for VPC routes and security groups."
  type        = list(string)
  default     = ["172.16.0.0/16"]
}

variable "onprem_devices" {
  description = "On-prem network devices: monitored by Zabbix, backed up to S3 and given lab.internal DNS names"
  type = map(object({
    ip       = string
    platform = string # "ios_xe" or "vrp"
  }))
  default = {
    edge-csr1 = { ip = "172.16.1.1", platform = "ios_xe" }
    core-ce1  = { ip = "172.16.1.2", platform = "vrp" }
  }

  validation {
    condition     = alltrue([for d in values(var.onprem_devices) : contains(["ios_xe", "vrp"], d.platform)])
    error_message = "platform must be ios_xe or vrp."
  }
}

# ---------- AWS network ----------
variable "vpcs" {
  description = <<-EOT
    VPCs attached to the Transit Gateway.
    segment = "shared": reachable from everything (monitoring, DNS).
    segment = "spoke":  reaches shared + on-prem only; spokes cannot reach each other.
    public  = true:     gets an Internet Gateway and public subnets (only the shared VPC needs one).
  EOT
  type = map(object({
    cidr    = string
    segment = string
    public  = bool
  }))
  default = {
    shared   = { cidr = "10.100.0.0/16", segment = "shared", public = true }
    app-prod = { cidr = "10.110.0.0/16", segment = "spoke", public = false }
    app-dev  = { cidr = "10.120.0.0/16", segment = "spoke", public = false }
  }

  validation {
    condition     = alltrue([for v in values(var.vpcs) : contains(["shared", "spoke"], v.segment)])
    error_message = "segment must be shared or spoke."
  }
  validation {
    condition     = length([for v in values(var.vpcs) : v if v.segment == "shared"]) == 1
    error_message = "Exactly one VPC must be in the shared segment."
  }
}

variable "tgw_bgp_asn" {
  type    = number
  default = 64512
}

# ---------- VPN ----------
variable "vpn_tunnel_inside_cidrs" {
  description = "Fixed /30 inside CIDRs for the two tunnels, so device templates are predictable. Must be inside 169.254.0.0/16 and not a reserved AWS range."
  type        = list(string)
  default     = ["169.254.10.0/30", "169.254.10.4/30"]
}

# ---------- DNS ----------
variable "private_zone_name" {
  type    = string
  default = "lab.internal"
}

variable "enable_resolver_inbound" {
  description = "Create a Route 53 Resolver inbound endpoint so on-prem can resolve lab.internal. Costs about USD 0.25/hour, so off by default."
  type        = bool
  default     = false
}

# ---------- Backups ----------
variable "backup_bucket_name" {
  description = "Globally unique S3 bucket name for config backups"
  type        = string
}

variable "backup_retention_days" {
  description = "How long old (noncurrent) config versions are kept"
  type        = number
  default     = 90
}

# ---------- Monitoring host ----------
variable "monitoring_instance_type" {
  description = "Zabbix server + Postgres + Grafana want about 4 GB RAM"
  type        = string
  default     = "t3.medium"
}

variable "ssm_parameter_prefix" {
  description = "Where the monitoring host reads its secrets from (SSM Parameter Store). Create these by hand, see docs/runbook.md."
  type        = string
  default     = "/nw-lab"
}

variable "timezone" {
  type    = string
  default = "Asia/Kuala_Lumpur"
}

variable "create_test_hosts" {
  description = "Tiny EC2 instances in each spoke VPC to ping from on-prem"
  type        = bool
  default     = true
}
