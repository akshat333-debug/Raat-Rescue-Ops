#!/usr/bin/env bash
# Deploy the raat-rescue-ops stack. Plain `sam deploy` fails in our account (D-25):
# the server-side SAM transform and CloudFormation's use of our login session are rejected.
# So: build + package with SAM, expand the transform locally, deploy through the rro-cfn-deploy role.
# Usage (from repo root): backend/deploy.sh <artifact-bucket>
set -euo pipefail
BUCKET=${1:?artifact bucket, e.g. rro-sam-artifacts-xxxxxx}
REGION=ap-southeast-2
cd "$(dirname "$0")"
# AI deps for the enrich Lambda, as linux arm64 wheels (sam build would fetch macOS ones)
# reinstalled only when requirements change, so an unchanged layer is not re-uploaded (48 MB)
if ! cmp -s layers/ai/requirements.txt ../.build/ai-layer.req; then
  rm -rf ../.build/ai-layer && ../.venv/bin/pip install -q --platform manylinux2014_aarch64 --platform manylinux_2_28_aarch64 --python-version 3.12 \
    --only-binary=:all: -r layers/ai/requirements.txt -t ../.build/ai-layer/python
  cp layers/ai/requirements.txt ../.build/ai-layer.req
fi
sam build
sam package --s3-bucket "$BUCKET" --s3-prefix raat-rescue-ops --output-template-file .aws-sam/packaged.yaml --region $REGION
AWS_REGION=$REGION ../.venv/bin/python translate.py .aws-sam/packaged.yaml .aws-sam/cfn.json
ROLE=$(aws iam get-role --role-name rro-cfn-deploy --query Role.Arn --output text)
aws cloudformation deploy --template-file .aws-sam/cfn.json --stack-name raat-rescue-ops \
  --capabilities CAPABILITY_IAM --role-arn "$ROLE" --region $REGION --no-fail-on-empty-changeset
aws cloudformation describe-stacks --stack-name raat-rescue-ops --region $REGION --query 'Stacks[0].Outputs' --output table
