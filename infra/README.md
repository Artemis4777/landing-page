# AWS deployment

The backend uses CloudFormation. The ECR repository and backend API are separate stacks so the image repository exists before the Lambda stack refers to an image in it.

## Text-only staging design

See the [private editor runbook](../docs/private-editor.md) before any AWS work.
Use fresh stacks only. The earlier draft included an HTTP API and image
resources. Applying this revision to an existing stack could remove them.

- `ecr.yaml` holds immutable release images. The image publishing helper is
  `backend/scripts/publish_lambda_image.sh`.
- `backend.yaml` takes the immutable `ApiImageUri`. It owns the posts table,
  Cognito pool and client, Authors group, logs and direct-invoke Lambda.
- `editor.yaml` provides a separate empty hosting app. Invocation starts off.
- `reader.yaml` is the independent [static reader](../docs/amplify-reader.md).
- After backend and reader bootstrap, `runner.yaml` scopes an operator-assumed
  role to the new release table and reader. Follow the [runner setup and
  recovery steps](../docs/runner.md). Enable both private event mappings only after the staging checks.
