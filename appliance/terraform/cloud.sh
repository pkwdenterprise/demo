#!/bin/sh
# Day-to-day use of the machine that Terraform created.
#   ./cloud.sh wake      start it
#   ./cloud.sh sleep     stop it, so that only its disk costs money
#   ./cloud.sh status    is it on?
#   ./cloud.sh connect   open the demo at http://localhost:8080 until you press Ctrl+C
#   ./cloud.sh log       follow the setup
# Needs the AWS CLI with the Session Manager plugin, and an active AWS sign-in.
set -eu
cd "$(dirname "$0")"
[ $# -eq 1 ] || { sed -n '2,8s/^# *//p' "$0"; exit 2; }
id=$(terraform output -raw instance_id)
region=$(terraform output -raw region)
state() { aws ec2 describe-instances --region "$region" --instance-ids "$id" --query 'Reservations[0].Instances[0].State.Name' --output text; }
forward() {
  aws ssm start-session --region "$region" --target "$id" --document-name AWS-StartPortForwardingSession \
    --parameters "portNumber=$1,localPortNumber=$1" > /dev/null &
}

case "$1" in
  wake)
    aws ec2 start-instances --region "$region" --instance-ids "$id" > /dev/null
    aws ec2 wait instance-running --region "$region" --instance-ids "$id"
    echo "It's on. The demo takes a few more minutes. See ./cloud.sh log" ;;
  sleep)
    aws ec2 stop-instances --region "$region" --instance-ids "$id" > /dev/null
    aws ec2 wait instance-stopped --region "$region" --instance-ids "$id"
    echo "It's off. Only the disk costs money now." ;;
  status) echo "The machine is $(state)." ;;
  connect)
    [ "$(state)" = running ] || { echo "It's off. Run ./cloud.sh wake first." >&2; exit 1; }
    trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
    trap 'exit 0' INT TERM
    forward 8080; forward 8081; forward 8082
    echo "Appliance     http://localhost:8080"
    echo "Mock Workday  http://localhost:8081"
    echo "ServiceNow    http://localhost:8082 (only if simulated)"
    echo "Press Ctrl+C to disconnect."
    wait ;;
  log)
    aws ssm start-session --region "$region" --target "$id" --document-name AWS-StartInteractiveCommand \
      --parameters 'command=["sudo tail -n 40 -f /var/log/appliance.log"]' ;;
  *) echo "Unknown: $1" >&2; exit 2 ;;
esac
