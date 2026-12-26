# Runs without an AWS account: terraform test
mock_provider "aws" {
  mock_data "aws_ec2_instance_type_offerings" {
    defaults = { locations = ["us-east-1b", "us-east-1a"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_data "aws_ssm_parameter" {
    defaults = { insecure_value = "ami-0123456789abcdef0" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_instance" {
    defaults = { arn = "arn:aws:ec2:us-east-1:123456789012:instance/i-0123456789abcdef0", id = "i-0123456789abcdef0" }
  }
}

variables {
  budget_email = "someone@example.com"
}

run "defaults" {
  assert {
    condition     = aws_instance.this.root_block_device[0].encrypted
    error_message = "The disk must be encrypted."
  }
  assert {
    condition     = aws_instance.this.metadata_options[0].http_tokens == "required" && aws_instance.this.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "Containers must not reach the machine's AWS role."
  }
  assert {
    condition     = aws_vpc_security_group_egress_rule.https.from_port == 443 && aws_vpc_security_group_egress_rule.https.to_port == 443
    error_message = "Only HTTPS may leave."
  }
  assert {
    condition     = aws_scheduler_schedule.stop.schedule_expression == "cron(0 20 * * ? *)"
    error_message = "The machine must stop every night."
  }
  assert {
    condition     = strcontains(aws_instance.this.user_data, "options+=(--standin)") && !strcontains(aws_instance.this.user_data, "get-parameter")
    error_message = "Without an instance, it must use the simulated ServiceNow."
  }
}

run "real_servicenow" {
  variables {
    servicenow_url      = "https://dev123456.service-now.com"
    servicenow_username = "appliance.demo"
    stop_at             = "18:30"
  }
  assert {
    condition     = strcontains(aws_instance.this.user_data, "--name '/private-ai-appliance/servicenow-password'") && !strcontains(aws_instance.this.user_data, "--standin")
    error_message = "The password must come from Parameter Store."
  }
  assert {
    condition     = aws_scheduler_schedule.stop.schedule_expression == "cron(30 18 * * ? *)"
    error_message = "stop_at isn't used."
  }
}

run "half_a_servicenow_setup" {
  command = plan
  variables {
    servicenow_url = "https://dev123456.service-now.com"
  }
  expect_failures = [aws_instance.this]
}

run "unsafe_values" {
  command = plan
  variables {
    revision       = "main; curl evil"
    servicenow_url = "https://example.com"
    chat_model     = "$(id)"
    stop_at        = "8pm"
  }
  expect_failures = [var.revision, var.servicenow_url, var.chat_model, var.stop_at]
}
