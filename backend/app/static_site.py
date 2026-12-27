"""Opt-in single-host local publisher. Serve only the current symlink."""

import hashlib
import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from typing import Any

from boto3.dynamodb.conditions import Attr
from fastapi import HTTPException

from app.auth import local_author_mode_enabled
from app.schemas.posts import PublishedPost

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND / ".local-site"
HEAD = {"PK": "SITE", "SK": "PUBLICATION"}


def _snapshot(table: Any, post_id: str, replacement: dict | None) -> list[dict]:
    # Avoid lagging secondary indexes and the public API's listing limit.
    posts = []
    options = {}
    while True:
        page = table.scan(
            ConsistentRead=True,
            FilterExpression=Attr("SK").eq("POST") & Attr("status").eq("published"),
            **options,
        )
        posts.extend(item for item in page["Items"] if item["id"] != post_id)
        if not page.get("LastEvaluatedKey"):
            break
        options["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    if replacement and replacement["status"] == "published":
        posts.append(replacement)
    posts.sort(key=lambda item: (item["published_at"], item["id"]), reverse=True)
    return [PublishedPost(**item).model_dump(mode="json") for item in posts]


def fingerprint(directory: Path) -> str:
    files = {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*")) if path.is_file()
    }
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def _render(posts: list[dict], directory: Path) -> None:
    source = os.getenv("LOCAL_RESUME_PDF")
    if source and os.getenv("LOCAL_STATIC_SITE") == "true" and local_author_mode_enabled():
        from app.resume import local_resume

        (directory / "resume.pdf").write_bytes(local_resume(source))
    subprocess.run(
        ["node", "--import", "tsx", "scripts/render-public.tsx", str(directory)],
        cwd=BACKEND.parent / "frontend",
        input=json.dumps(posts),
        text=True,
        check=True,
        capture_output=True,
        timeout=60,
    )


@contextmanager
def site_lock():
    if not local_author_mode_enabled():
        raise HTTPException(503, "Static publishing requires local author mode.")
    import fcntl

    ROOT.mkdir(exist_ok=True)
    with (ROOT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def publication_status(table: Any) -> dict:
    job = table.get_item(Key=HEAD, ConsistentRead=True).get("Item", {})
    intended = job.get("release_id")
    current = ROOT / "current"
    active = str(current.readlink()) if current.is_symlink() and current.is_dir() else None
    state = "active" if intended == active else "pending"
    return {**job, "active": active, "state": state if intended else "untracked"}


def activate(table: Any, release_id: str) -> None:
    # Caller holds the filesystem lock through this check and rename.
    status = publication_status(table)
    if status.get("release_id") != release_id:
        raise HTTPException(409, "Superseded release.")
    if status["state"] == "active":
        return
    if not (ROOT / release_id).is_dir():
        raise HTTPException(503, "Missing release. Rebuild from the committed posts.")
    pending = ROOT / "pending"
    pending.unlink(missing_ok=True)
    pending.symlink_to(release_id)
    pending.replace(ROOT / "current")


@contextmanager
def stage_publication(table: Any, post_id: str, replacement: dict | None):
    if os.getenv("PRIVATE_EDITOR") == "true":
        from app.releases import intent

        yield intent(post_id, replacement)
        return
    if os.getenv("LOCAL_STATIC_SITE") != "true":
        yield []
        return
    previous = publication_status(table).get("release_id")
    guard = {"ConditionExpression": "attribute_not_exists(PK)"}
    if previous:
        guard = {
            "ConditionExpression": "release_id = :previous",
            "ExpressionAttributeValues": {":previous": previous},
        }
    directory = Path(mkdtemp(prefix="release-", dir=ROOT))
    try:
        _render(_snapshot(table, post_id, replacement), directory)
        digest = fingerprint(directory)
    except Exception as exc:
        rmtree(directory, ignore_errors=True)
        raise HTTPException(503, "Static build failed. Nothing changed. Try again.") from exc

    # Keep complete candidates even on ambiguous transaction failures.
    action = "rebuild"
    if post_id:
        action = "delete" if replacement is None else (
            "publish" if replacement["status"] == "published" else "unpublish"
        )
    job = {**HEAD, "release_id": directory.name, "post_id": post_id, "action": action}
    job["fingerprint"] = digest
    yield [{"Put": {"TableName": table.name, "Item": job, **guard}}]
    try:
        activate(table, directory.name)
    except Exception as exc:
        raise HTTPException(503, f"Saved. Site switch unconfirmed. Check release {directory.name} before retrying.") from exc


def main():
    import argparse

    from app.routes.posts import get_posts_table

    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--retry")
    args = parser.parse_args()
    if os.getenv("LOCAL_STATIC_SITE") != "true" or not local_author_mode_enabled():
        raise SystemExit("Enable local author mode and LOCAL_STATIC_SITE first.")
    with site_lock():
        table = get_posts_table()
        if args.retry:
            activate(table, args.retry)
        elif not args.status:
            with stage_publication(table, "", None) as writes:
                table.meta.client.transact_write_items(TransactItems=writes)
        print(json.dumps(publication_status(table)))


if __name__ == "__main__":
    main()
