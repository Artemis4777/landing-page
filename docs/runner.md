# Publishing the static reader

On a fresh stack with scheduling enabled, use Publish, Unpublish or delete
a published post, then use **Check delivery** on the phone. The editor can
close immediately after commit. AWS behavior has not been verified. All
staging steps require separate approval and synthetic content.

## Automatic delivery

[EventBridge Scheduler](https://docs.aws.amazon.com/lambda/latest/dg/with-eventbridge-scheduler.html)
invokes a private image Lambda asynchronously every two minutes. Allow for
minute-level precision, cold starts, previous work and propagation. Budget
for about 21,600 checks per 30 days, including idle invokes, strong reads,
logs and image storage. No provisioned compute or public endpoint.
[Scheduler trust](https://docs.aws.amazon.com/scheduler/latest/UserGuide/cross-service-confused-deputy-prevention.html)
is bound to the account and dedicated group. Its role can invoke only this
function. Restrict PassRole, schedule creation and image changes to deployers.

The worker ignores event data and strongly reads only the current head
before deciding to work. Only pending qualifies. There is no stream,
subscription or editor-side send to lose, and no journal write can wake the
worker. A missed tick leaves durable work for the next one. A duplicate
can poll a pending deployment again. [Reserved concurrency](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html)
of one serializes ticks. Verify at least 101 unreserved units before setup.
[Scheduler retries](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-properties-scheduler-schedule-retrypolicy.html)
and [Lambda function-error retries](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html)
are zero, both event ages 60 seconds. Throttling, drops and duplicate
delivery remain possible.

Each attempt conditionally spends one of twelve slots before rendering,
including crashes. Allow up to 900 seconds per invocation, including the
60-second render and sequential edge checks. Queued or running deployments
return pending for another tick. An interrupted invocation resumes from
the journal. Errors stop automatic work. The tick after twelve unfinished
attempts records error without clearing any routing barrier. After 20
minutes without a claim the status API reports stalled for pending work.
Check delivery shows unconfirmed for either case. Stalled is observational,
so a restored schedule can still resume. Inspect Scheduler drops, Lambda
errors, throttles, async age and duration, and the current head. Never
change the release ID or reset the attempt counter to force a retry.

## Local image check

Run `bash backend/scripts/check_runner_image.sh` at the desired commit
with BuildKit. It builds a single linux/amd64 [Lambda image](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)
from tracked source and runs a read-only, offline render and ZIP check as
an unprivileged user. Python and Node bases are digest pinned. Refresh
backend/runner.lock under Python 3.12 on Linux x86-64 with
`uv pip compile backend/requirements.txt runner.in --no-header --no-annotate`
where runner.in contains awslambdaric. Review pins and the frontend lock.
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
   digest. Leave ScheduleState DISABLED. Supply runner.yaml with the backend ReleaseTableName, reader AppName,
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
   outputs, READER_INSTANCE and READER_GROUP to Identity Center identifiers,
   INACTIVE_CANARY and PREVIEW_CANARY to distinct known protected HTTPS files,
   and LOGIN_ORIGIN and LOGIN_PATH to the independently verified HTTPS sign-in
   origin and exact redirect path. Check valid and invalid sessions manually.
   Anonymous probes follow no redirects and accept only empty 302/303/307
   challenges to that destination. If the real provider differs, stop for
   review. No generic error or blanket redirect counts as proof.
4. After verifying the gates, role and image, enable ScheduleState through
   CloudFormation. Observe delivery from the phone without CLI intervention.
   For manual recovery first disable scheduling, wait for queued and active
   invocations to drain and verify no other writer. From backend run `python -m app.runner --release "$ID"` with the current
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
pending before confirmation, private saves before and after publish, publish,
unpublish and published deletion. Compare the alias and active deployment
bytes for /, /index.html, CSS, blog and every post with clean, slash and
index.html paths. Require empty 404/410 for withdrawn paths. Verify every
inactive URL challenges anonymously, including prior generated domains.
Repeat with warm caches, multiple networks, conditional requests and old
cookies. Stop the editor and verify the reader independently. Exercise lost
responses, denied upload, restart, duplicate and competing workers and a
withdrawal mid-render. Disable the schedule through a publish, check stalled,
restore it and verify catch-up. Verify no deployment on idle ticks, draft
changes or journal updates. Test exhaustion and inspect redacted logs.
Measure worst-case history and path probes against the 15-minute limit.
Stop adoption if a single pass cannot finish with margin. Record propagation time and any exposure. Probe cost
grows with paths and history. Review limits and retention before real use.
No probe establishes global invalidation or recalls downloaded copies.
