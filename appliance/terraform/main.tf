# One machine with a graphics card, reachable only through AWS Session Manager. Nothing is open to the internet.

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

# Not every zone has graphics machines, so pick one that does.
data "aws_ec2_instance_type_offerings" "zones" {
  location_type = "availability-zone"
  filter {
    name   = "instance-type"
    values = [var.instance_type]
  }
}

# Amazon's own image, with the graphics driver and Docker already installed.
data "aws_ssm_parameter" "image" {
  name = "/aws/service/deeplearning/ami/x86_64/base-oss-nvidia-driver-gpu-al2023/latest/ami-id"
}

locals {
  secret_name = "/${var.name}/servicenow-password"
  account     = data.aws_caller_identity.current.account_id
  partition   = data.aws_partition.current.partition
}

# ---- network ----
resource "aws_vpc" "this" {
  cidr_block           = "10.20.0.0/24"
  enable_dns_hostnames = true
  tags                 = { Name = var.name }
}

resource "aws_subnet" "this" {
  vpc_id            = aws_vpc.this.id
  cidr_block        = "10.20.0.0/26"
  availability_zone = sort(data.aws_ec2_instance_type_offerings.zones.locations)[0]
  # A public address is far cheaper than a NAT gateway, which charges by the hour even while the machine is stopped.
  map_public_ip_on_launch = true
  tags                    = { Name = var.name }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = var.name }
}

resource "aws_route_table" "this" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = { Name = var.name }
}

resource "aws_route_table_association" "this" {
  subnet_id      = aws_subnet.this.id
  route_table_id = aws_route_table.this.id
}

resource "aws_security_group" "this" {
  name        = var.name
  description = "Nothing in, HTTPS out"
  vpc_id      = aws_vpc.this.id
}

resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.this.id
  description       = "ServiceNow, AWS, and downloads of the demo and the model"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

# ---- what the machine may do in AWS ----
resource "aws_iam_role" "machine" {
  name = "${var.name}-machine"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy_attachment" "session_manager" {
  role       = aws_iam_role.machine.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# The policy above can also read every parameter in the account. This limits the machine to its own.
resource "aws_iam_role_policy" "own_secret_only" {
  name = "own-secret-only"
  role = aws_iam_role.machine.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect      = "Deny"
      Action      = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath", "ssm:GetParameterHistory"]
      NotResource = "arn:${local.partition}:ssm:${var.region}:${local.account}:parameter${local.secret_name}"
    }]
  })
}

resource "aws_iam_instance_profile" "machine" {
  name = "${var.name}-machine"
  role = aws_iam_role.machine.name
}

# ---- machine ----
resource "aws_instance" "this" {
  ami                                  = data.aws_ssm_parameter.image.insecure_value
  instance_type                        = var.instance_type
  subnet_id                            = aws_subnet.this.id
  vpc_security_group_ids               = [aws_security_group.this.id]
  iam_instance_profile                 = aws_iam_instance_profile.machine.name
  instance_initiated_shutdown_behavior = "stop"
  user_data_replace_on_change          = true
  user_data = templatefile("${path.module}/startup.sh.tftpl", {
    region              = var.region
    repository          = var.repository
    revision            = var.revision
    chat_model          = var.chat_model
    servicenow_url      = var.servicenow_url
    servicenow_username = var.servicenow_username
    secret_name         = local.secret_name
  })

  root_block_device {
    volume_type = "gp3"
    volume_size = var.disk_gb
    encrypted   = true
  }

  # Containers are one network step further away, so they can't use the machine's own AWS role.
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  tags        = { Name = var.name }
  volume_tags = { Name = var.name, Project = var.name }

  lifecycle {
    ignore_changes = [ami] # a newer image mustn't replace the machine and its data
    precondition {
      condition     = (var.servicenow_url == "") == (var.servicenow_username == "")
      error_message = "Set servicenow_url and servicenow_username together, or leave both empty."
    }
  }

  depends_on = [aws_route_table_association.this, aws_vpc_security_group_egress_rule.https, aws_iam_role_policy.own_secret_only, aws_iam_role_policy_attachment.session_manager]
}

# ---- cost ----
resource "aws_iam_role" "stop" {
  name = "${var.name}-nightly-stop"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Action = "sts:AssumeRole", Principal = { Service = "scheduler.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
    }]
  })
}

resource "aws_iam_role_policy" "stop" {
  name = "stop-this-machine"
  role = aws_iam_role.stop.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "ec2:StopInstances", Resource = aws_instance.this.arn }]
  })
}

resource "aws_scheduler_schedule" "stop" {
  name                         = "${var.name}-nightly-stop"
  schedule_expression          = "cron(${tonumber(split(":", var.stop_at)[1])} ${tonumber(split(":", var.stop_at)[0])} * * ? *)"
  schedule_expression_timezone = var.timezone
  flexible_time_window { mode = "OFF" }
  target {
    arn      = "arn:${local.partition}:scheduler:::aws-sdk:ec2:stopInstances"
    role_arn = aws_iam_role.stop.arn
    input    = jsonencode({ InstanceIds = [aws_instance.this.id] })
  }
}

resource "aws_budgets_budget" "this" {
  name         = var.name
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_email]
  }
}

output "instance_id" {
  value = aws_instance.this.id
}

output "region" {
  value = var.region
}

output "secret_name" {
  description = "Where to put the ServiceNow password, if you use a real instance."
  value       = local.secret_name
}
