# Publishing the static reader

This is an operator-run pull worker for a small, fresh site. Nothing schedules
it, and no CI job deploys it. **A pending release stays pending until someone
runs the worker.** AWS behavior has not been verified. All staging steps below
require separate approval and synthetic content.

## Data boundary

The [private editor](private-editor.md) invokes only the editor Lambda. With
PRIVATE_EDITOR=true, Publish, Unpublish and deletion of published posts
commit the version-guarded post change, a public projection or removal, and
a random release ID in one [DynamoDB transaction](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html).
The release table holds only the intended public rows, the SITE/PUBLICATION
head and probe inventory. Save Draft and deletion of a private draft leave
that table untouched. Never seed it from the draft table or restore an old
table directly into production. Protect backups and history as sensitive.

The editor shows the latest site-wide result on load, after a publication
request and via Check delivery. The protected GET /api/author/posts/release
returns only state, action and ID. A public snapshot means committed intent.
The old site may still be visible, including after a withdrawal or deletion.
A confirmed result records a past observation from one network position.

New changes coalesce into one complete desired site. Strong scans alone do
not give snapshot isolation. Each publication also changes the head. The
worker checks the head after rendering and conditionally journals every step
against both ID and revision. Concurrent losers can leave inactive artifacts.
A conditional promoting flag precedes the sole alias write and blocks
publication transactions until the exact route is observed. No timed lock
takeover. Keep one operator and prohibit every other alias writer, automatic
promotion, native rollback and out-of-band gate changes.

## Approved staging setup only

1. Follow [fresh stack order](../infra/README.md) and both gate runbooks.
   Use one account and region. Keep the reader free of custom domains, extra
   aliases, source integration and backend. Bootstrap an active harmless
   production deployment plus inactive production and preview canaries.
   Verify manual all-at-once routing, disabled skew protection, the reader's
   non-active production and all-preview team gates, and the editor's two
   all-deployment gates. Independently verify owner-only groups. Run the
   editor guard before enabling invocation or uploading editor code.
2. Supply runner.yaml with the backend ReleaseTableName, reader AppName,
   discovered production ENVIRONMENT alias name and a dedicated same-account
   OperatorRole name. Inspect effective IAM with the approved staging identity.
   Check denial on PostsTable, release POST/PATH writes, other aliases,
   preview writes, editor invocation, IAM and access-control changes.
   The role allows release table reads and SITE updates. Only the two upload
   ticket operations have a regional wildcard resource. Verify service action
   names, ARN shapes and restrictions before use. Never widen on error.
3. Use an isolated clean checkout with the same code, Python 3.12, Node 24,
   backend requirements and frontend npm ci for each attempt. Supply only
   temporary runner role credentials. Keep editor, mock and local-site
   variables unset. Pin RELEASE_TABLE and READER_PRODUCTION_ARN to the stack
   outputs, READER_INSTANCE and READER_GROUP to Identity Center identifiers,
   INACTIVE_CANARY and PREVIEW_CANARY to distinct known protected HTTPS files,
   and LOGIN_ORIGIN and LOGIN_PATH to the independently verified HTTPS sign-in
   origin and exact redirect path. Check valid and invalid sessions manually.
   Anonymous probes follow no redirects and accept only empty 302/303/307
   challenges to that destination. If the real provider differs, stop for
   review. No generic error or blanket redirect counts as proof.
4. From backend run `python -m app.runner --release "$ID"` with the current
   editor ID. Omitting --release processes the latest head. The worker
   rebuilds from public rows only, checks the ZIP digest, uses
   [source uploads](https://docs.aws.amazon.com/amplify/latest/APIReference/API_CreateSourceUpload.html)
   and a PREBUILT_ARTIFACT deployment, then requests
   [100 percent routing](https://docs.aws.amazon.com/boto3/latest/reference/services/amplifygen3/client/update_alias_routing.html).
   No editor endpoint accepts an artifact, hostname or routing instruction.

## Recovery

- Exit 0 means idle or confirmed. Repeating a confirmed ID is a no-op.
  Exit 2 means a queued or in-progress deployment. Wait and repeat the same
  command. Other failures exit nonzero. Check the current ID, journal,
  deployment history and alias before retrying. If status writes failed,
  the editor may still show pending. Never log credentials or upload URLs.
- Retry the same ID first, including after a process restart. The journal
  reconciles upload metadata, deployment description and source, and routing.
  Keep the same renderer and dependencies. If a ticket or upload was lost,
  verify no deployment started and append --renew-upload with the explicit
  ID. For a proven FAILED, EXPIRED or CANCELLED deployment before promotion,
  use --retry-failed with the explicit ID. A missing or ambiguous deployment
  creation must be investigated. Do not guess its ID.
- On a lost routing response, repeat the same ID. The runner observes the
  alias without resending the switch. If the target never appears, including
  a crash before sending, stop. Freeze writers and obtain provider evidence
  that no switch can still land before a separately reviewed repair. Never
  clear the barrier on a timer. A blocked editor action must be resubmitted
  after reconciliation. A stale ID cannot select an old release.
- After a route change, failure can mean the new site is already visible.
  Restore gates if needed, check stale caches and repeat probes. No automatic
  rollback. A newly committed withdrawal supersedes an older release once
  the barrier clears. Recover by rebuilding current intent only.

## Staging acceptance

Run the [reader drills](amplify-reader.md#required-staging-evidence) and
[editor checks](private-editor.md) with unique disposable markers. Verify
pending before running, private saves before and after publish, publish,
unpublish and published deletion. Compare the alias and active deployment
bytes for /, /index.html, CSS, blog and every post with clean, slash and
index.html paths. Require empty 404/410 for withdrawn paths. Verify every
inactive URL challenges anonymously, including prior generated domains.
Repeat with warm caches, multiple networks, conditional requests and old
cookies. Stop the editor and verify the reader independently. Exercise lost
responses, denied upload, restart, duplicate and competing workers and a
withdrawal mid-render. Record propagation time and any exposure. Probe cost
grows with paths and history. Review limits and retention before real use.
No probe establishes global invalidation or recalls downloaded copies.
