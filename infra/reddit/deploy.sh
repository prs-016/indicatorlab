#!/usr/bin/env bash
# Build the Reddit pipeline image (linux/arm64), push it to ECR, and deploy the schedules, Lambda,
# Fargate task and alarms with SAM. Run from anywhere; needs Docker (colima) and AWS credentials.
#   infra/reddit/deploy.sh you@example.com [bucket-name]
set -euo pipefail
EMAIL="${1:?usage: deploy.sh <alert-email> [bucket-name]}"
BUCKET="${2:-indicatorlab-data}"
REGION="${AWS_REGION:-$(aws configure get region)}"   # your AWS CLI Region (us-east-2 on the free-plan project)
REPO_NAME="indicatorlab-reddit"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"
TAG="$(git -C "$ROOT" rev-parse --short HEAD)$(git -C "$ROOT" diff --quiet || echo -dirty)"
IMAGE="$REGISTRY/$REPO_NAME:$TAG"

aws ecr describe-repositories --region "$REGION" --repository-names "$REPO_NAME" >/dev/null 2>&1 \
  || aws ecr create-repository --region "$REGION" --repository-name "$REPO_NAME" \
       --image-scanning-configuration scanOnPush=true >/dev/null
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY"
docker buildx build --platform linux/arm64 --provenance=false -f "$ROOT/infra/reddit/Dockerfile" \
  -t "$IMAGE" --push "$ROOT"

# Default VPC: its public subnets and default security group (the Fargate task only makes outbound calls).
VPC="$(aws ec2 describe-vpcs --region "$REGION" --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)"
SUBNETS="$(aws ec2 describe-subnets --region "$REGION" --filters Name=vpc-id,Values="$VPC" \
  --query 'Subnets[].SubnetId' --output text | tr '\t' ',')"
SG="$(aws ec2 describe-security-groups --region "$REGION" --filters Name=vpc-id,Values="$VPC" \
  Name=group-name,Values=default --query 'SecurityGroups[0].GroupId' --output text)"

# Hosted dashboard publishing (--mode publish, daily and after each weekly run). Off if the dashboard stack
# is missing. India history needs the indicatorlab-api Function URL; Hong Kong is published only when
# INDICATORLAB_HK_EXPORT_URI is set, i.e. after the team approves it (docs/hk_static_export.md).
dash() { aws cloudformation describe-stacks --region "$REGION" --stack-name indicatorlab-dashboard \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text 2>/dev/null || true; }
DASH_BUCKET="$(dash BucketName)"; DIST="$(dash DistributionId)"
[ "$DASH_BUCKET" = "None" ] && DASH_BUCKET=""; [ "$DIST" = "None" ] && DIST=""
INDIA_API="$(aws lambda get-function-url-config --region "$REGION" --function-name indicatorlab-api \
  --query FunctionUrl --output text 2>/dev/null || true)"
HK_URI="${INDICATORLAB_HK_EXPORT_URI:-}"
echo "dashboard publish: bucket=${DASH_BUCKET:-off} distribution=${DIST:-none} india=${INDIA_API:+on} hk=${HK_URI:-off}"
# sam rejects "Key=" with an empty value, so only set values are passed. A parameter left out keeps the
# stack's current value (the template default on first deploy): to turn HK off again, pass HkExportUri
# explicitly, e.g. by editing it in the CloudFormation console.
OVERRIDES=("ImageUri=$IMAGE" "BucketName=$BUCKET" "AlertEmail=$EMAIL" "SubnetIds=$SUBNETS" "SecurityGroupId=$SG")
[ -n "$DASH_BUCKET" ] && OVERRIDES+=("DashboardBucket=$DASH_BUCKET")
[ -n "$DIST" ] && OVERRIDES+=("DistributionId=$DIST")
[ -n "$INDIA_API" ] && OVERRIDES+=("IndiaApiUrl=$INDIA_API")
[ -n "$HK_URI" ] && OVERRIDES+=("HkExportUri=$HK_URI")

sam deploy --region "$REGION" --stack-name indicatorlab-reddit \
  --template-file "$ROOT/infra/reddit/template.yaml" --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM \
  --no-fail-on-empty-changeset --resolve-s3 --image-repository "$REGISTRY/$REPO_NAME" \
  --parameter-overrides "${OVERRIDES[@]}"
echo "deployed $IMAGE"
