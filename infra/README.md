# AWS deployment

The backend uses CloudFormation. The ECR repository and backend API are separate stacks so the image repository exists before the Lambda stack refers to an image in it.

## Whole-site architecture

**Target architecture.** The templates define the resources below. Editor
invocation and automatic delivery start disabled. Local tests use fakes for
cloud interactions. Verify access and delivery in staging before real use.

### Reading and writing

```mermaid
flowchart TD
    A[Author] --> G["IAM Identity Center<br/>Amplify team gate"]
    G --> E["Separate Amplify app<br/>Next.js editor"]
    E --> C["Cognito sign-in<br/>Authors group"]
    C --> S["Editor server<br/>Direct IAM invocation"]
    S --> L["Private FastAPI Lambda<br/>DynamoDB writes"]
    L --> P["Posts table<br/>Includes drafts"]
    L --> T["Release table<br/>Public rows + head"]
```

- **Visitors** get static files without an API or database call. Require team
  access for all reader previews and inactive production URLs, including old releases.
- **Authors** must pass the team gate on every editor deployment and sign in
  separately with Cognito. The production editor role can invoke the
  backend when enabled. Keep source builds off because they share that role.
  There is no public production API Gateway.
- **Draft saves** touch only posts. Publish, unpublish and published deletion
  atomically change the post, add or remove its public projection and record
  a pending release ID. The previous site can still be visible.

### From pending release to public files

```mermaid
flowchart TD
    T["Release table<br/>Pending head"] --> F["Filtered DynamoDB<br/>Streams event"]
    F --> W["Private runner Lambda<br/>Read public projection"]
    W --> B["Render full static site<br/>Recheck release ID"]
    B --> U["Upload inactive build<br/>Check access"]
    U --> Q2["Delayed SQS recheck<br/>only if queued<br/>or building"]
    Q2 -->|Ready| M["Guard switch<br/>Update alias"]
    M --> R["Active Amplify reader"]
    V["Visitor"] --> D["Default URL or<br/>optional domain<br/>and DNS"]
    D --> R
    R --> Q["Probe live and old URLs<br/>Record delivery result"]
```

**Automatic delivery** requires `DeliveryEnabled=true` after staging checks.
Both event mappings default to off. The DynamoDB Streams filter matches a
pending publication head at revision zero. The worker renders only public
rows from the release table and journals progress by release ID and revision.
Only queued or building deployments trigger a delayed SQS check. The worker
checks the ID, pending state and expected step before continuing.

**Manual recovery** requires disabling both mappings, waiting for active
invocations to drain and confirming there is no other writer. If a switch
is uncertain, reconcile the actual route before retrying. Follow the
[recovery runbook](../docs/runner.md#recovery) to rebuild current intent.
Never promote an old snapshot to recover.

### What remains

- **Required before real use** — prove IAM boundaries, team gates, Cognito
  sign-in and phone publishing in staging. Check old CDN URLs and withdrawal
  with warm caches. Rehearse a clean Lambda image build and recovery, then
  review costs, including probes and any queue polling.
- **Optional** — add a custom domain and DNS after the default reader works.
  Keep custom domains off during runner staging.
- **Deferred** — images, private media storage and passkeys.

## Text-only staging design

See the [private editor runbook](../docs/private-editor.md) before any AWS work.
Use fresh stacks only. Updating an existing stack could remove HTTP API or
image resources.

- `ecr.yaml` provides separate API and runner repositories. Publish the API image with
  `backend/scripts/publish_lambda_image.sh`.
- `backend.yaml` takes the immutable `ApiImageUri`. It owns the posts and release tables,
  release stream, Cognito pool and client, Authors group, logs and direct-invoke Lambda.
- `editor.yaml` provides a separate empty hosting app. Invocation starts off.
- `reader.yaml` is the independent [static reader](../docs/amplify-reader.md).
- After backend and reader bootstrap, `runner.yaml` provisions the worker,
  queues, event mappings and a role shared with the recovery operator. Follow the [runner setup and
  recovery steps](../docs/runner.md). Enable both private event mappings only after the staging checks.
