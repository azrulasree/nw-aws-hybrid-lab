# ---------- Test hosts: one tiny instance per spoke VPC ----------
# Ping targets that prove the routing: on-prem and shared can reach them,
# but app-prod's host cannot reach app-dev's host (TGW segmentation).
resource "aws_instance" "test" {
  for_each               = aws_security_group.test_host
  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = "t3.nano"
  subnet_id              = aws_subnet.this["${each.key}-private-${local.azs[0]}"].id
  vpc_security_group_ids = [each.value.id]
  iam_instance_profile   = aws_iam_instance_profile.test_host[0].name

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    encrypted   = true
  }

  tags = { Name = "${var.project}-${each.key}-test" }
}
