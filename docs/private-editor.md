# Private text editor rehearsal

No cloud deployment has been tested. The reader still gets only prebuilt
static files and no backend permissions. Never upload the Next.js application
to the reader. Publishing changes DynamoDB state. The [publishing runner](runner.md) handles delivery separately.

## Offline checks

Use Node with the frontend lockfile installed and Python with
`backend/requirements-dev.txt` installed. From the repository root run

```sh
(cd frontend && npx tsx --test scripts/editor-server.test.ts && npm run test:e2e)
(cd backend && python -m pytest -q)
cfn-lint -r us-east-1 -t infra/editor.yaml infra/backend.yaml infra/reader.yaml
```

Playwright uses Chromium at /author/sign-in and intercepts Cognito and
same-origin post requests. The server test injects a verifier and fake
invoker. A separate Python test sends a synthetic HTTP v2 event directly
through Mangum with a signed fixture token and mocked DynamoDB. The static
test serves generated files over loopback. The original local author mode
still talks directly to the loopback backend per the root README. Never
proxy local sign-in or configure local mode in a hosted build.

## Future staging only, after approval

1. Verify service, region, pricing and [Basic team access](https://docs.aws.amazon.com/amplify/latest/userguide/pricing.html).
   Use a fresh account-scoped editor app name distinct from the reader.
   Confirm the IAM Identity Center instance and dedicated group contain only
   the owner. Check membership independently in Cognito Authors. No public
   sign-up. Use synthetic content. Review recovery before enabling access.
2. Use the [fresh stack sequence](../infra/README.md). Pin FunctionName to the
   function name in EditorFunctionArn in the same region and account.
   Keep EnableInvoke=no. No Git, domains, integrations, builds, automatic
   promotion or uploads. Even an inactive deployment can have a working URL.
   Limit deployment and IAM changes to a controlled release principal.
3. The [app schema](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-amplifygen3-app.html)
   lacks the team provider and environment gate. Inspect
   [access-control get](https://docs.aws.amazon.com/cli/latest/reference/amplifygen3/access-control/get.html)
   with explicit --app and --region, then each environment with -e.
   Stop on conflicting state or unknown errors. On a fresh empty app only,
   configure missing protection in order, waiting for ACTIVE before enable
   and ENABLED on both environments before proceeding.

   ```sh
   set -eu
   aws amplifygen3 access-control edit --app "$APP" --region "$REGION" --type team --instance-arn "$INSTANCE" --group-id "$GROUP"
   # Wait for ACTIVE and confirm the exact instance and group.
   aws amplifygen3 access-control enable --app "$APP" --region "$REGION" -e preview --scope all
   aws amplifygen3 access-control enable --app "$APP" --region "$REGION" -e production --scope all
   ```

4. Before **each** upload, permission change, promotion or rollback require
   success from the read-only guard, using pinned Production and InvokeRole
   stack outputs and a current boto3 with amplifygen3 support.

   ```sh
   AWS_DEFAULT_REGION="$REGION" python backend/scripts/check_editor.py "$PRODUCTION_ARN" "$INSTANCE" "$GROUP" "$INVOKE_ROLE" || exit 1
   ```

   The guard checks control-plane state only. It cannot enforce IAM changes,
   group membership or continuous edge protection. First use an inert probe
   with invocation off. Check signed-out and wrong-group denial on both
   environments, active and inactive deployment URLs, aliases, default
   domains, alternate hostnames, IPv4 and IPv6 where available. Test deep
   links, assets, GET and writes, direct requests and warmed caches. Repeat
   after every change. If uncertain, stop, revoke invoke, isolate deployments
   and restore the gate before retrying. Never disable protection for testing.
5. [Scoped mode](https://docs.aws.amazon.com/cli/latest/reference/amplifygen3/env/edit.html)
   limits runtime to integration permissions. Direct Lambda invocation here
   is custom. Production FULL exposes only the dedicated role's permissions
   to runtime. Builds also use the role, so keep source builds disabled.
   Inspect trust and effective policies before approving EnableInvoke=yes.
   Allow only lambda:InvokeFunction on the exact backend ARN. Verify denial
   for other functions, data services, preview and reader. Check for function
   URLs, gateway routes, resource policies and other invocation grants.
6. Build in a clean frontend checkout with NEXT_PUBLIC_COGNITO_USER_POOL_ID
   and NEXT_PUBLIC_COGNITO_CLIENT_ID from the backend outputs, no local mode
   or API URL. Validate and pin the Gen 3 Next.js adapter before packaging
   its .amplify output for a prebuilt upload. A plain Next build is insufficient.
   Supply server-only EDITOR_FUNCTION_ARN and EDITOR_ORIGIN (canonical HTTPS
   origin without trailing slash) only in gated production. Confirm the
   adapter forwards Authorization, Origin and Sec-Fetch-Site and preserves
   private no-store. Do not loosen checks if headers are missing.
7. Test the owner on a phone through both sign-ins, password challenge,
   recovery, refresh, sign-out from both sessions, expiry and group removal.
   Verify author denials without invocation, no tokens or drafts in logs,
   no image or local-session route, draft privacy, conflicts, publish and
   withdrawal using disposable posts. Check response size limits for the
   unpaginated author list before real use. No passkeys or images in scope.
