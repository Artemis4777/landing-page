# AWS deployment

The backend uses CloudFormation. The ECR repository and backend API are separate stacks so the image repository exists before the Lambda stack refers to an image in it.

## Initial deployment

Run these commands from the repository root with Docker, AWS CLI, and credentials for the intended AWS account and region:

```bash
aws cloudformation deploy \
  --template-file infra/ecr.yaml \
  --stack-name personal-blog-ecr \
  --region us-east-1

cd backend
AWS_REGION=us-east-1 bash scripts/publish_lambda_image.sh
cd ..
```

Copy the printed image URI, then deploy the backend stack. Replace the origin with the eventual frontend origin:

```bash
aws cloudformation deploy \
  --template-file infra/backend.yaml \
  --stack-name personal-blog-backend \
  --region us-east-1 \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    ApiImageUri=123456789012.dkr.ecr.us-east-1.amazonaws.com/personal-blog-api:release-<commit> \
    AllowedOrigins=https://example.com
```

For local frontend development, include `http://localhost:3000` as another comma-separated `AllowedOrigins` value. Keep the deployed origins as narrow as possible.

After the backend stack is created, add the site owner as a Cognito user and put that user in the `Authors` group. The pool disables public self-registration. The `AuthorAppClient` is a browser client with SRP sign-in and no client secret.

The Lambda image is immutable and tagged with the source commit by default. For each API change, push a new image and update the backend stack's `ApiImageUri` parameter to that new tag.

## Resources in these stacks

- `ecr.yaml`: private ECR repository with scan-on-push and a rolling image retention rule.
- `backend.yaml`: on-demand DynamoDB table with three indexes, a private versioned S3 image bucket, Cognito user pool and `Authors` group, Lambda execution role, container-image Lambda, and API Gateway HTTP API.
- DynamoDB point-in-time recovery and S3 versioning are enabled. The table, image bucket, user pool, and logs are retained when the stack is deleted.

The public site, its hosting distribution, custom domain, and DNS records will be added after the frontend rendering/hosting choice is settled. This backend stack already creates a separate CloudFront distribution for public image delivery. If the frontend also uses CloudFront, we can revisit whether the distributions should be combined. Do not deploy this stack with the localhost origin as its only allowed origin for production.
