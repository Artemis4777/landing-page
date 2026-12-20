"""Opt-in single-process local publisher. Serve only the current symlink."""

import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp
from threading import Lock
from typing import Any

from boto3.dynamodb.conditions import Attr
from fastapi import HTTPException

from app.auth import local_author_mode_enabled
from app.schemas.posts import PublishedPost

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND / ".local-site"
_lock = Lock()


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


def _render(posts: list[dict], directory: Path) -> None:
    subprocess.run(
        ["node", "--import", "tsx", "scripts/render-public.tsx", str(directory)],
        cwd=BACKEND.parent / "frontend",
        input=json.dumps(posts),
        text=True,
        check=True,
        timeout=60,
    )


@contextmanager
def stage_publication(table: Any, post_id: str, replacement: dict | None):
    if os.getenv("LOCAL_STATIC_SITE") != "true":
        yield
        return
    if not local_author_mode_enabled():
        raise HTTPException(503, "Static publishing requires local author mode.")

    with _lock:
        current = ROOT / "current"
        pending = ROOT / "pending"
        directory = None
        try:
            try:
                ROOT.mkdir(exist_ok=True)
                directory = Path(mkdtemp(dir=ROOT))
                _render(_snapshot(table, post_id, replacement), directory)
                pending.unlink(missing_ok=True)
                pending.symlink_to(directory.name)
                if current.exists() and not current.is_symlink():
                    raise OSError("Expected a symlink")
            except Exception as exc:
                raise HTTPException(503, "Static build failed. Nothing changed. Try again.") from exc

            yield  # The conditional database transaction must succeed first.
            try:
                pending.replace(current)
            except OSError as exc:
                raise HTTPException(503, "Database saved but site switch failed. Rebuild locally.") from exc
        finally:
            if directory and pending.is_symlink():
                pending.unlink()
            if directory and current.resolve() != directory:
                rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    from app.routes.posts import get_posts_table

    if os.getenv("LOCAL_STATIC_SITE") != "true" or not local_author_mode_enabled():
        raise SystemExit("Enable local author mode and LOCAL_STATIC_SITE first.")
    with stage_publication(get_posts_table(), "", None):
        pass
