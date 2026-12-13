#!/usr/bin/env bash
set -euo pipefail

REGION="${AWS_REGION:-$(aws configure get region)}"
if [[ -z "$REGION" ]]; then
  echo "Set AWS_REGION or configure a default AWS region." >&2
  exit 1
fi

REGISTRY_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
REPOSITORY="${ECR_REPOSITORY_NAME:-personal-blog-api}"
IMAGE_TAG="${IMAGE_TAG:-release-$(git rev-parse --short HEAD)}"
REGISTRY="${REGISTRY_ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com"
IMAGE_URI="${REGISTRY}/${REPOSITORY}:${IMAGE_TAG}"

aws ecr get-login-password --region "$REGION" \
  | docker login --username AWS --password-stdin "$REGISTRY"
docker build --platform linux/amd64 -t "$IMAGE_URI" .
docker push "$IMAGE_URI"
printf 'Lambda image: %s\n' "$IMAGE_URI"
