# AWS deployment

The backend uses CloudFormation. The ECR repository and backend API are separate stacks so the image repository exists before the Lambda stack refers to an image in it.

## Whole-site architecture

**Target design only.** The charts show the code and templates on `main`
through #8. Local tests use fakes for cloud interactions. Live AWS behavior
remains unverified. The custom domain is optional.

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
    O["Operator starts runner"] --> W["Read release head<br/>and public rows only"]
    W --> B["Render full static site<br/>Recheck release ID"]
    B --> U["Upload inactive build<br/>Check access<br/>and readiness"]
    U --> M["Guard switch<br/>Update alias"]
    M --> R["Active Amplify reader"]
    V["Visitor"] --> D["Default URL or<br/>optional domain<br/>and DNS"]
    D --> R
    R --> Q["Probe live and old URLs<br/>Record delivery result"]
```

**Manual on main (#8).** The runner reads the release table, never private
posts. It journals progress against the release ID and revision. If a switch
is uncertain, stop and reconcile the actual route before retrying. Follow
[manual recovery](../docs/runner.md) to rebuild current intent. Never promote
an old snapshot to recover.

**Draft #9 only (unmerged at `ac838b7`).** A filtered DynamoDB Streams
mapping wakes a private worker for a new pending head at revision zero.
Only queued or building deployments need delayed SQS rechecks tied to that
release and step. Both mappings start disabled. Tests use fakes.

### What remains

- **Required before real use** — prove IAM boundaries, team gates, Cognito
  sign-in and phone publishing in staging. Check old CDN URLs and withdrawal
  with warm caches. Rehearse a clean Lambda image build and recovery, then
  review costs, including probes and any queue polling.
- **Optional** — add a custom domain and DNS after the default reader works.
  The current runner rehearsal requires no custom domain.
- **Deferred** — images, private media storage and passkeys.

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
