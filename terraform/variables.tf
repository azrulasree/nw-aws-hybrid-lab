variable "region" {
  type    = string
  default = "ap-southeast-1"
}

variable "onprem_public_ip" {
  description = "Public IP of the on-prem VPN router"
  type        = string
}

variable "onprem_bgp_asn" {
  type    = number
  default = 65010
}

variable "tgw_bgp_asn" {
  type    = number
  default = 64512
}

variable "onprem_cidrs" {
  description = "On-prem lab prefixes allowed into AWS"
  type        = list(string)
  default     = ["172.16.0.0/16"]
}

variable "vpcs" {
  description = "VPCs to attach to the Transit Gateway"
  type = map(object({
    cidr = string
    azs  = list(string)
  }))
  default = {
    shared = { cidr = "10.100.0.0/16", azs = ["ap-southeast-1a", "ap-southeast-1b"] }
    app    = { cidr = "10.110.0.0/16", azs = ["ap-southeast-1a", "ap-southeast-1b"] }
  }
}

variable "private_zone_name" {
  type    = string
  default = "lab.internal"
}

variable "backup_bucket_name" {
  description = "Globally unique S3 bucket name for config backups"
  type        = string
}
