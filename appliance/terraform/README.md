# Run the demo on AWS

This creates one machine with a graphics card, so the chat can use a larger open model. Nothing is open to the internet: you reach it through AWS Session Manager, and it stops itself every night.

It has been checked with `terraform validate` and offline tests, but not yet created in a real AWS account.

## What it costs

About $0.81 an hour while it's on, and $8 a month for the disk. That is about $16 a month for 10 hours of use, $40 for 40, and $600 if it is never stopped. These are for `g6.xlarge` in US East (N. Virginia), before tax, from third-party price lists in December 2026. Check the [AWS calculator](https://calculator.aws) first.

## Before you start

1. Install [Terraform](https://developer.hashicorp.com/terraform/install), the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and its [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html).
2. Sign in with `aws configure sso` once, then `aws sso login`. This needs IAM Identity Center turned on in your account. If you named the sign-in profile, run `export AWS_PROFILE=<name>`. Never put keys in these files.
3. In the AWS console, open **Service Quotas → Amazon EC2 → Running On-Demand G and VT instances**. If it is below 4, request 4. New accounts often start at 0, and approval can take a day or more.

## Create it

```bash
cd appliance/terraform
cp terraform.tfvars.example terraform.tfvars   # then add your email address for budget warnings
terraform init
terraform apply                                # shows the plan and asks first
./cloud.sh log                                 # wait for "Ready", then press Ctrl+C
```

The first start downloads about 25 GB, so allow 15 to 30 minutes. That is an estimate.

## Use it

| Command | What it does |
| --- | --- |
| `./cloud.sh wake` | Starts the machine |
| `./cloud.sh connect` | Opens the demo at http://localhost:8080 until you press Ctrl+C |
| `./cloud.sh sleep` | Stops the machine, so only the disk costs money |
| `./cloud.sh status` | Says whether it's on |
| `./cloud.sh log` | Follows the setup |

- The demo starts from the beginning each time the machine wakes. The model stays on the disk.
- The first question after waking can take a few minutes, while the model loads.
- The machine stops every day at 20:00 New York time. Change `stop_at` and `timezone` in `terraform.tfvars`.
- The budget email covers the whole AWS account. It warns, but it doesn't stop anything.

To remove everything, including the disk and the model, run `terraform destroy`.

## With a real ServiceNow instance

1. Prepare the instance with the steps in the [appliance README](../README.md#with-a-servicenow-developer-instance).
2. Put the password in Parameter Store. Terraform never sees it, so it isn't in the state file:

   ```bash
   read -rs PASSWORD
   aws ssm put-parameter --region us-east-1 --type SecureString --name /private-ai-appliance/servicenow-password --value "$PASSWORD"
   unset PASSWORD
   ```

3. Set `servicenow_url` and `servicenow_username` in `terraform.tfvars`, then run `terraform apply`. This replaces the machine, so it downloads the model again.

Run the instance's `setup` step again whenever the machine wakes, because the demo starts from the beginning. To delete the password later, use `aws ssm delete-parameter`. `terraform destroy` doesn't remove it.

## How it's protected

- No incoming connections are allowed, and only HTTPS may leave.
- The disk is encrypted.
- The machine's AWS role allows Session Manager and reading that one password. Containers can't use the role.
- Terraform's state file stays on your computer, and git ignores it. If several people deploy, keep it in a private S3 bucket.

The core is cut off by its Docker network, as on your own computer. The machine itself can reach any HTTPS address, because it needs to download the demo and the model. For customer data, use separate subnets for the core and the gateway, limit outbound traffic to Workday and ServiceNow, and add real sign-in.

## Test the Terraform

```bash
terraform init -backend=false
terraform validate
terraform test   # needs no AWS account
```
