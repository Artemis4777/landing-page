# Resume delivery

The public homepage links to **/resume.pdf** only in releases containing
that file. Without it, Resume explains that no copy is available. Next.js
on the editor port has no PDF and keeps that fallback. Share the active
reader origin, never a deployment hostname.

The text-only stacks have no image bucket. The runner stack owns one
private versioned source bucket with public access blocked. Its role can
read only the selected version of `public/resume.pdf`, with no listing,
latest read or write. No editor, reader or author API grants are needed.
This trades storage of old versions and one fetch per render for simple
recovery. The PDF travels in the existing full static ZIP. No new CDN,
database setting, signed reader URL, event mapping or request-time code.

## Local rehearsal

Use [local static publishing](local-static.md) with backend dev dependencies.
Before initial build and API startup, from backend run

```sh
export LOCAL_RESUME_PDF="$(mktemp)"
python - <<'PY'
import os
from pypdf import PdfWriter
writer = PdfWriter()
writer.add_blank_page(200, 300)
writer.write(os.environ["LOCAL_RESUME_PDF"])
PY
```

Visit http://127.0.0.1:8080/ and open Resume. Stop the API, change the
blank page size and rerun the Python block and `python -m app.static_site`.
For withdrawal unset LOCAL_RESUME_PDF and rebuild. Restart the API with
the same configuration. Never place source files under Git or the web root.

## Operator procedure after separate staging approval

Use blank synthetic files throughout testing. For eventual public use
accept only a separately supplied, explicitly approved contact-free copy.
Review text, links, metadata, active content and attachments manually.
The size (5 MiB), format and page checks cannot sanitize or redact PDFs.

1. Freeze publishing. Resolve pending or ambiguous work and drain the
   [runner](runner.md) before changing its configuration. Keep delivery
   disabled during stack changes. Start with the default empty ResumeVersion.
   Verify bucket versioning is effective. Use the ResumeBucket output as
   BUCKET and a separate uploader with s3:PutObject on this exact key.
2. To add or replace, set FILE to the reviewed path outside the checkout.
   Record the returned nonempty, non-null VersionId. Upload alone changes
   nothing on the reader.

   ```sh
   aws s3api put-object --bucket "$BUCKET" --key public/resume.pdf \
     --body "$FILE" --content-type application/pdf --query VersionId --output text
   ```

3. Update the runner stack parameter ResumeVersion to that exact ID, or
   explicitly clear it to withdraw. Preserve other parameters. Verify the
   resulting role and worker environment. For manual recovery set
   RESUME_BUCKET and RESUME_VERSION to the same values. Keep the pin fixed
   through confirmation. Missing, denied or invalid configured objects
   stop delivery before upload. Restore access or correct the pin before
   retrying. A journaled ZIP digest prevents substituting different bytes
   mid-delivery. Follow runner recovery if an upload already started.
4. A stack change does not publish. Re-enable delivery and intentionally
   publish a reviewed post, or request an asset-only rebuild without touching
   drafts. For the latter, while publication is frozen use the runner role
   with RELEASE_TABLE set to the public projection table. Set PREVIOUS to
   the confirmed release ID, or explicitly empty for a pristine table.
   Run from backend with runner dependencies and the stack region.

   ```python
   import os, time, uuid, boto3
   previous = os.environ["PREVIOUS"]
   new = "release-" + str(uuid.uuid4())
   values = {":id": new, ":pending": "pending", ":zero": 0,
             ":now": int(time.time()), ":action": "rebuild"}
   guard = "attribute_not_exists(PK)"
   if previous:
       guard = "release_id = :old AND #s = :done AND attribute_not_exists(promoting)"
       values.update({":old": previous, ":done": "confirmed"})
   print(new, flush=True)
   boto3.resource("dynamodb").Table(os.environ["RELEASE_TABLE"]).update_item(
       Key={"PK": "SITE", "SK": "PUBLICATION"},
       ConditionExpression=guard,
       UpdateExpression="SET release_id=:id, #s=:pending, #r=:zero, touched=:now, "
                        "#a=:action REMOVE journal, attempts, next_step",
       ExpressionAttributeNames={"#s": "state", "#r": "revision", "#a": "action"},
       ExpressionAttributeValues=values)
   ```

5. Check delivery for the new ID before reopening publishing. Check the
   homepage and actual PDF bytes, application/pdf response and inline or
   download behavior on desktop and phone. Verify denial of anonymous S3
   access, other versions, other keys and inactive deployments. Check warm
   browsers, conditional requests and multiple edges for replacement or
   an empty 404/410 after withdrawal. The runner checks bytes and inactive
   gates but cannot certify global cache expiry. Verify cache headers and
   revalidation in staging. If stale, keep publication frozen and restrict
   access until resolved. Never promise recall of downloaded copies.

Deleting a source version does not withdraw the public file. Roll back by
pinning a reviewed earlier version and making a new release. Keep retained
bucket versions, old deployments and local candidates private. Review and
remove unused versions separately once recovery no longer needs them.
