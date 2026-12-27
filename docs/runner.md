# Publishing the static reader

On a fresh stack with delivery enabled, use Publish, Unpublish or delete
a published post, then use **Check delivery** on the phone. The editor can
close immediately after commit. AWS behavior has not been verified. All
staging steps require separate approval and synthetic content.

## Automatic delivery

The release table emits NEW_IMAGE [stream records](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Streams.html).
Every publication transaction replaces SITE/PUBLICATION with a random
release ID, pending state and numeric revision zero. The [Lambda filter](https://docs.aws.amazon.com/lambda/latest/dg/with-ddb-filtering.html)
matches both keys and those two attributes inside dynamodb. Numbers are
encoded as strings. Both initial inserts and replacements qualify. Draft
actions produce no release writes. Claiming work increments revision before
any journal changes, so progress cannot wake delivery. Keep this invariant.
Only the release table's [stream read permissions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/iam-policy-example-lamda-process-dynamodb-streams.html)
are added for that source. Protect stream access like release data.

[Stream mappings](https://docs.aws.amazon.com/lambda/latest/dg/with-ddb.html)
deliver at least once. TRIM_HORIZON includes retained records during
initialization. Allow for propagation. Batch size one, five function retries
and a 24-hour maximum age bound replay. Throttling can delay newer records.
The stream expires after 24 hours. Check the durable head after outages,
mapping changes or discarded records. Re-enabling may require manual recovery.

Queued or building deployments and transient read failures (such as a
provider timeout or a 503 probe) use the same bounded retries. Each attempt
rechecks safety conditions. Unexpected content, identity or routing and
unconfirmed external writes still stop automatic work. The worker sends
the release ID and next step to a private standard queue with a 90-second
delay, then checkpoints the step. Both mappings share one reserved execution
slot and one-record batches. Verify at least 101 unreserved concurrency units.
Each invocation checks the current ID, pending state and expected step.
Duplicate sends can occur after a crash. A failed send or checkpoint fails
the source invocation for redelivery. A replay can poll the same deployment
but cannot repeat a journaled promotion. Keep one writer. Never increase
concurrency without redesigning this handoff.

[Queue visibility](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
is 90 minutes, six times the 900-second function timeout. Allow for slow
redelivery. Messages expire after one day and move to FailedChecks after
four unsuccessful receives. Inspect failures there within 14 days.
Each claim spends one of twelve release attempts even on crash. Errors
stop automatic work. A final pending result becomes error. After 20 minutes
without a claim the editor status reports stalled for pending work, including
lost events or exhausted source retries. Check delivery shows unconfirmed.
A late retry can still resume. Inspect iterator age, throttles, function
errors and queue depth before intervening. Never reset counters or barriers.

There are no scheduled reads or idle worker invocations. Lambda polls both
sources. [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/)
exempts Lambda trigger GetRecords calls. [SQS requests](https://aws.amazon.com/sqs/pricing/)
include empty receives even at idle. Budget for these plus active Lambda
duration, reads and writes, images and logs. Check regional rates and usage.

## Local image check

Run `bash backend/scripts/check_runner_image.sh` at the desired commit
with BuildKit. It builds a single linux/amd64 [Lambda image](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)
from tracked source and runs a read-only, offline render and ZIP check as
an unprivileged user. Python and Node bases are digest pinned. Refresh
backend/runner.lock under Python 3.12 on Linux x86-64 with
`uv pip compile backend/requirements.txt runner.in --no-header --no-annotate`
where runner.in contains awslambdaric and pypdf. Review pins and the frontend lock.
Keep the same image for recovery because renderer inputs affect digests.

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
2. Publish the checked image to RunnerImageRepositoryUri from ecr.yaml
   in the same region. Verify Lambda image retrieval permission and retain
   the digest. Supply RunnerImageUri with that repository URI and @sha256
   digest. Leave DeliveryEnabled false. Pass the backend ReleaseStreamArn output. Supply runner.yaml with the backend ReleaseTableName, reader AppName,
   discovered production ENVIRONMENT alias name and a dedicated same-account
   OperatorRole name. Inspect effective IAM with the approved staging identity.
   Check denial on PostsTable, release POST/PATH writes, other aliases,
   preview writes, editor invocation, IAM and access-control changes.
   The role allows release table reads and SITE updates. Only the two upload
   ticket operations have a regional wildcard resource. Verify service action
   names, ARN shapes and restrictions before use. Never widen on error.
3. Map the remaining runner parameters to the environment names below
   (ReaderInstance to READER_INSTANCE and so on). For manual recovery use
   the same worker image with entrypoint python and only temporary runner
   role credentials. Keep editor, mock and local-site
   variables unset. Pin RELEASE_TABLE and READER_PRODUCTION_ARN to the stack
   outputs. Match RESUME_BUCKET and RESUME_VERSION (including an explicit
   empty string) to the [Resume configuration](resume.md). Pin
   READER_INSTANCE and READER_GROUP to Identity Center identifiers,
   INACTIVE_CANARY and PREVIEW_CANARY to distinct known protected HTTPS files,
   and LOGIN_ORIGIN and LOGIN_PATH to the independently verified HTTPS sign-in
   origin and exact redirect path. Check valid and invalid sessions manually.
   Anonymous probes follow no redirects and accept only empty 302/303/307
   challenges to that destination. If the real provider differs, stop for
   review. No generic error or blanket redirect counts as proof.
4. After verifying the gates, role and image, set DeliveryEnabled to true through
   CloudFormation. Observe delivery from the phone without CLI intervention.
   For manual recovery first disable both mappings, wait for both mappings to stop and active
   invocations to drain and verify no other writer. From backend run `python -m app.runner --release "$ID"` with the current
   editor ID. Omitting --release processes the latest head. The worker
   rebuilds from public rows only, checks the ZIP digest, uses
   [source uploads](https://docs.aws.amazon.com/amplify/latest/APIReference/API_CreateSourceUpload.html)
   and a PREBUILT_ARTIFACT deployment, then requests
   [100 percent routing](https://docs.aws.amazon.com/boto3/latest/reference/services/amplifygen3/client/update_alias_routing.html).
   No editor endpoint accepts an artifact, hostname or routing instruction.

## Recovery

- Exit 0 means idle or confirmed. Repeating a confirmed ID is a no-op.
  Exit 2 means work remains pending. Wait and repeat the same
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
- If a journal update fails during delivery, the worker stops the attempt
  and strongly rereads the head. Pending work resumes from durable state.
  A missing barrier allows a fresh conditional claim. A committed barrier
  permits observation only, even when the acknowledgement was lost before
  the switch could be sent. If the read fails, rely on source redelivery.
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
pending before confirmation, private saves before and after publish, publish,
unpublish and published deletion. Compare the alias and active deployment
bytes for /, /index.html, /resume.pdf, CSS, blog and every post with clean, slash and
index.html paths. Require empty 404/410 for withdrawn paths. Verify every
inactive URL challenges anonymously, including prior generated domains.
Repeat with warm caches, multiple networks, conditional requests and old
cookies. Stop the editor and verify the reader independently. Exercise lost
responses, denied upload, restart, duplicate and competing workers and a
withdrawal mid-render. Disable both mappings through a publish, check stalled,
restore them and verify catch-up. Test send denial and duplicate checks.
Verify manual recovery after retention expires. Verify no invocation on idle, draft
changes or journal updates. Test exhaustion and inspect redacted logs.
Measure worst-case history and path probes against the 15-minute limit.
Stop adoption if a single pass cannot finish with margin. Record propagation time and any exposure. Probe cost
grows with paths and history. Review limits and retention before real use.
No probe establishes global invalidation or recalls downloaded copies.
