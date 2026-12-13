#!/usr/bin/env bash
set -u
R="${AWS_REGION:-eu-central-1}"
q() { aws "$@" --output text 2>/dev/null || echo "?"; }

printf '%-32s %s\n' "RDS databases"            "$(q rds describe-db-instances --region "$R" --query 'length(DBInstances)')"
printf '%-32s %s\n' "Lambda functions"         "$(q lambda list-functions --region "$R" --query "length(Functions[?starts_with(FunctionName,'iot-pipeline')])")"
printf '%-32s %s\n' "SQS queues"               "$(q sqs list-queues --region "$R" --queue-name-prefix iot-pipeline --query 'length(QueueUrls || `[]`)')"
printf '%-32s %s\n' "API Gateway APIs"         "$(q apigatewayv2 get-apis --region "$R" --query "length(Items[?Name=='iot-pipeline'])")"
printf '%-32s %s\n' "DynamoDB tables"          "$(q dynamodb list-tables --region "$R" --query "length(TableNames[?starts_with(@,'iot-pipeline')])")"
printf '%-32s %s\n' "S3 buckets iot-pipeline*" "$(q s3api list-buckets --query "length(Buckets[?starts_with(Name,'iot-pipeline')])")"
printf '%-32s %s\n' "VPCs (non-default)"       "$(q ec2 describe-vpcs --region "$R" --filters Name=isDefault,Values=false --query 'length(Vpcs)')"
printf '%-32s %s\n' "VPC endpoints"            "$(q ec2 describe-vpc-endpoints --region "$R" --query 'length(VpcEndpoints)')"
printf '%-32s %s\n' "NAT gateways (active)"    "$(q ec2 describe-nat-gateways --region "$R" --filter Name=state,Values=pending,available,deleting --query 'length(NatGateways)')"
printf '%-32s %s\n' "CloudWatch log groups"    "$(q logs describe-log-groups --region "$R" --log-group-name-prefix /aws/ --query "length(logGroups[?contains(logGroupName,'iot-pipeline')])")"
printf '%-32s %s\n' "IAM roles iot-pipeline*"  "$(q iam list-roles --query "Roles[?starts_with(RoleName,'iot-pipeline')]|length(@)")"
printf '%-32s %s\n' "Budgets (expected: 1)"    "$(q budgets describe-budgets --account-id "$(aws sts get-caller-identity --query Account --output text)" --query 'length(Budgets)')"
