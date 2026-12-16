#!/usr/bin/env bash
# Manage the spot worker fleet. Needs the AWS CLI v2 and credentials.
#
#   spot/aws/fleet.sh deploy subnet-aaa,subnet-bbb   create/update the stack (0 instances)
#   spot/aws/fleet.sh push                           upload the code bundle workers run
#   spot/aws/fleet.sh up 10                          run 10 spot instances
#   spot/aws/fleet.sh env                            print the exports Dakota's driver needs
#   spot/aws/fleet.sh status                         queue depth, dead letters, instances
#   spot/aws/fleet.sh down                           back to zero instances (stop paying)
#   spot/aws/fleet.sh delete                         remove everything (empties the bucket)
set -euo pipefail
STACK=${PZ_STACK:-pz-spot}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
out() { aws cloudformation describe-stacks --stack-name "$STACK" \
          --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

case "${1:-}" in
  deploy)
    aws cloudformation deploy --stack-name "$STACK" --template-file "$ROOT/spot/aws/stack.yaml" \
      --capabilities CAPABILITY_IAM --parameter-overrides "Subnets=$2" ;;
  push)
    tar czf /tmp/pz-code.tgz -C "$ROOT" circuit models sim spot
    aws s3 cp /tmp/pz-code.tgz "s3://$(out ResultsBucket)/code/piezo-frontend.tar.gz" ;;
  up)
    aws autoscaling set-desired-capacity --auto-scaling-group-name "$(out WorkerGroupName)" \
      --desired-capacity "$2" ;;
  down)
    aws autoscaling set-desired-capacity --auto-scaling-group-name "$(out WorkerGroupName)" \
      --desired-capacity 0 ;;
  env)
    echo "export PZ_DISPATCH=sqs"
    echo "export PZ_SQS_URL=$(out JobQueueUrl)"
    echo "export PZ_S3_BUCKET=$(out ResultsBucket)" ;;
  status)
    for q in JobQueueUrl DeadLetterQueueUrl; do
      echo -n "$q: "; aws sqs get-queue-attributes --queue-url "$(out $q)" \
        --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible \
        --query Attributes --output text
    done
    aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$(out WorkerGroupName)" \
      --query 'AutoScalingGroups[0].Instances[].[InstanceId,InstanceType,AvailabilityZone,LifecycleState]' \
      --output table ;;
  delete)
    aws s3 rm "s3://$(out ResultsBucket)" --recursive
    aws cloudformation delete-stack --stack-name "$STACK" ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
