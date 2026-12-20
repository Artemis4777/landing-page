# Gen 3 public reader rehearsal

This is an offline-tested provider for the [single-host publication proof](local-static.md).
The editor still publishes locally. A local 200 or active symlink says nothing
about hosted delivery. No AWS client, probes or automatic trigger are installed
in the web process. Keep the private editor and its authentication separate.

## Stack and bootstrap for a later approved staging exercise

1. Confirm the target account is on Basic, regional service and CloudFormation
   support, quotas, costs and Identity Center availability. Basic includes
   [team access](https://docs.aws.amazon.com/amplify/latest/userguide/pricing.html).
   OIDC and gradual deployment need a different plan. Plan selection is outside
   the stack. Start with a dedicated empty app and no domain.
2. [reader.yaml](../infra/reader.yaml) owns the
   [app](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-amplifygen3-app.html),
   its prescribed production and preview environments, and separate roles
   without permissions. Build commands intentionally fail source builds.
   Only prebuilt static files are eligible. There is no repository or backend.
   Validate offline with cfn-lint 1.64.0 using
   `cfn-lint -r us-east-1 -t infra/reader.yaml`. This checks a released
   schema, not regional availability for the intended account.
3. The schema has no identity provider or access-control properties.
   Use the [Gen 3 CLI](https://docs.aws.amazon.com/cli/latest/reference/amplifygen3/access-control/)
   in the dedicated app context only after approval. Check app, account and
   region first. Inspect existing configuration with access-control get
   at app level and for each environment. Configure missing pieces only,
   wait for asynchronous completion, and stop on conflicting settings.
   Never disable protection to resolve a provisioning error.

   ```sh
   aws amplifygen3 access-control edit --type team --instance-arn "$INSTANCE_ARN" --group-id "$GROUP_ID"
   aws amplifygen3 access-control enable -e preview --scope all
   aws amplifygen3 access-control enable -e production --scope non-active
   ```

4. Verify group assignment and actual signed-out challenges with harmless
   canary files only. Establish one inactive production canary and one preview
   canary. Verify first deployment and manual promotion behavior. Discover
   the production alias by ENVIRONMENT type via ListAliases. For optional
   manual DNS, update the stack with DomainName and ProductionAliasName.
   Verify the exact ARN, requested DNS records, certificate, ACTIVE status,
   HTTPS and hostname routing. Do not attach the editor domain.

## Explicit runner and retry

With frontend dependencies installed and backend dev requirements available,
run `cd backend && python -m pytest -q`. The adapter test uses the FastAPI
author endpoints, Moto, real rendering and a fake Gen 3 client. Check for skips.

The entry point is `Reader(client, app, production_arn, group_id, checks).publish(table, release_id)`.
Use a dedicated trusted runner with the local table and lock from #5.
Keep cloud credentials entirely out of mock author mode and the editor.
Supply a separately scoped amplifygen3 client (model checked against botocore
1.45.5, total_max_attempts=1), the production stack output and expected team.
Provide EdgeChecks with the same ARN, canary URLs, every custom origin without
trailing slashes, and independent anonymous challenge and GET functions.
No live probe implementation is enabled. Reject redirects to unrelated sites,
auth errors, missing canaries and responses containing protected bytes.
A generic 403 or 404 alone cannot establish a working sign-in challenge.

Use one writer and preserve the private .local-site directory, including
reader.json and previous releases. Rebuild pre-fingerprint releases first.
The committed fingerprint binds the rendered tree. The provider follows the
[AWS CLI ZIP protocol](https://github.com/aws/aws-cli/blob/v2/awscli/customizations/amplifygen3/deploy/uploader.py)
and [manual alias update](https://github.com/aws/aws-cli/blob/v2/awscli/customizations/amplifygen3/api.py).
Retry the same ID after a timeout or pending result. It reads upload metadata,
deployment history or routing before proceeding. Never log presigned URLs.
A missing ticket, terminal failure or ambiguous creation may require a fresh
committed rebuild. Investigate uncertain routing before advancing. Do not
clear the journal to force a retry. Only a returned deployment ID confirms
the observed switch. No distributed lock or atomic CDN invalidation is implied.

## Required staging evidence

* Check clean URLs, index variants, CSS, generated deployment URLs, preview
  and every custom hostname before and after publishing, editing, deleting
  and withdrawing a unique marker. Warm caches first. Repeat from multiple
  edges, with old cookies, conditional GETs and ordinary browser caches.
  Measure convergence and stale exposure. The conservative probe expects
  empty 404/410 responses for removed pages. A branded error needs separate
  review. Verify cache headers and invalidation before relying on withdrawal.
* Exercise a lost upload, deployment and promotion response. Verify no
  duplicate promotion, no traffic splitting and no automatic switch.
  Block out-of-band deployment, gate changes and alias changes for operators
  and CI. A privileged native rollback could make withdrawn text active and
  public again. Restore renderer code and rebuild **current** committed posts
  for rollback. Prove historical links stay gated through that drill.
* If protection, history coverage, DNS, or withdrawal cannot be demonstrated,
  stop before uploading real content. Previously downloaded copies cannot
  be recalled. No staging, DNS or AWS operations were run in this rehearsal.
