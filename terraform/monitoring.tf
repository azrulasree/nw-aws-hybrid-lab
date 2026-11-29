# ---------- Monitoring host: Zabbix + Grafana in Docker on EC2 ----------
#
# The whole ../monitoring folder is zipped and uploaded to S3. At boot the instance
# downloads it, pulls secrets from SSM Parameter Store, and runs `docker compose up`.
# Zabbix hosts, templates and Telegram alerting are configured by the zabbix-bootstrap
# container, so the stack comes up fully configured with no clicks.
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

data "archive_file" "monitoring" {
  type        = "zip"
  source_dir  = "${path.module}/../monitoring"
  output_path = "${path.module}/.build/monitoring.zip"
  excludes    = [".env", "devices.json", "docker-compose.override.yml", "**/__pycache__/**", "**/.pytest_cache/**"]
}

resource "aws_s3_object" "monitoring_bundle" {
  bucket = aws_s3_bucket.backups.id
  # Content hash in the key: a changed bundle means new user_data, which replaces the instance
  key    = "bootstrap/monitoring-${data.archive_file.monitoring.output_md5}.zip"
  source = data.archive_file.monitoring.output_path
  etag   = data.archive_file.monitoring.output_md5
}

locals {
  monitoring_subnet_key = "${local.shared_vpc}-public-${local.azs[0]}"
  monitoring_private_ip = cidrhost(aws_subnet.this[local.monitoring_subnet_key].cidr_block, 10)

  devices_json = jsonencode([
    for name, d in var.onprem_devices : {
      name     = name
      ip       = d.ip
      platform = d.platform
      fqdn     = "${name}.${var.private_zone_name}"
    }
  ])
}

resource "aws_instance" "monitoring" {
  ami                         = data.aws_ssm_parameter.al2023.value
  instance_type               = var.monitoring_instance_type
  subnet_id                   = aws_subnet.this[local.monitoring_subnet_key].id
  private_ip                  = local.monitoring_private_ip
  associate_public_ip_address = true # outbound internet only; the SG has no inbound internet rule
  vpc_security_group_ids      = [aws_security_group.monitoring.id]
  iam_instance_profile        = aws_iam_instance_profile.monitoring.name

  metadata_options {
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 2          # containers (Grafana CloudWatch) can reach IMDS
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }

  user_data_replace_on_change = true
  user_data = templatefile("${path.module}/templates/monitoring_user_data.sh.tftpl", {
    region       = var.region
    bucket       = aws_s3_bucket.backups.id
    bundle_key   = aws_s3_object.monitoring_bundle.key
    ssm_prefix   = var.ssm_parameter_prefix
    timezone     = var.timezone
    devices_json = local.devices_json
  })

  tags = { Name = "${var.project}-monitoring" }

  depends_on = [aws_route.default_igw, aws_iam_role_policy.monitoring]
}
