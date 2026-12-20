import os
from contextlib import nullcontext
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import uuid4

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import require_author
from app.routes.posts import consistent_posts
from app.schemas.author_posts import AuthorPost, PostDraftInput
from app.static_site import HEAD, stage_publication

router = APIRouter(prefix="/api/author/posts", tags=["author posts"])
AuthorIdentity = Annotated[dict[str, Any], Depends(require_author)]
PostsTable = Annotated[Any, Depends(consistent_posts)]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _assert_slug_available(table: Any, slug: str, current_id: str | None = None) -> None:
    result = table.query(
        IndexName="SlugIndex",
        KeyConditionExpression=Key("GSI2PK").eq(f"SLUG#{slug}"),
        Limit=5,
    )
    if any(item.get("id") != current_id for item in result.get("Items", [])):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That post URL is already in use.")


def _conflict() -> HTTPException:
    return HTTPException(409, "This post changed. Copy your edits and reload before trying again.")


def _read(table: Any, post_id: str) -> tuple[dict, AuthorPost] | None:
    # Each body may be 300 KB. Only the POST row has secondary index keys.
    rows = table.query(KeyConditionExpression=Key("PK").eq(f"POST#{post_id}"), ConsistentRead=True)["Items"]
    items = {row["SK"]: row for row in rows}
    post = items.get("POST")
    if not post:
        return None
    draft = items.get("DRAFT")
    # A query concurrent with a transaction can observe a mixed pair.
    if post.get("draft_version") != (draft["version"] if draft else None):
        raise _conflict()
    fields = {**post, **(draft["content"] if draft else {})}
    fields["has_private_changes"] = draft is not None and post["status"] == "published"
    fields["slug_locked"] = post.get("slug_locked", False) or post["status"] == "published"
    return post, AuthorPost(**fields)


def _current(table: Any, post_id: str, version: str) -> tuple[dict, AuthorPost]:
    result = _read(table, post_id)
    if not result:
        raise HTTPException(404, "Post not found.")
    if result[1].version != version:
        raise _conflict()
    return result


def _commit(table: Any, post_id: str, version: str | None, post: dict | None, draft: dict | None,
            publication: list) -> None:
    # One atomic replacement. Conditional writes also reject retries against a
    # newer version, including a publish retried after a subsequent unpublish.
    key = {"PK": f"POST#{post_id}", "SK": "POST"}
    if version is None:
        condition = {"ConditionExpression": "attribute_not_exists(PK)"}
    elif version == "legacy":
        condition = {
            "ConditionExpression": "attribute_exists(PK) AND attribute_not_exists(#v)",
            "ExpressionAttributeNames": {"#v": "version"},
        }
    else:
        condition = {
            "ConditionExpression": "#v = :expected",
            "ExpressionAttributeNames": {"#v": "version"},
            "ExpressionAttributeValues": {":expected": version},
        }

    def write(key: dict, item: dict | None, guard: dict) -> dict:
        if item is None:
            return {"Delete": {"TableName": table.name, "Key": key, **guard}}
        return {"Put": {"TableName": table.name, "Item": {**key, **item}, **guard}}

    try:
        table.meta.client.transact_write_items(
            TransactItems=[
                write(key, post, condition),
                write({**key, "SK": "DRAFT"}, draft, {}),
                *publication,
            ]
        )
    except ClientError as exc:
        reasons = exc.response.get("CancellationReasons", [])
        if publication and reasons and reasons[-1].get("Code") == "ConditionalCheckFailed":
            raise HTTPException(409, "Publication busy. Check delivery and retry.") from exc
        if any(
            reason.get("Code") in {"ConditionalCheckFailed", "TransactionConflict"}
            for reason in exc.response.get("CancellationReasons", [])
        ):
            raise _conflict() from exc
        raise HTTPException(503, "Could not save the change. Reload to check the post.") from exc


def _save(
    table: Any,
    post_id: str,
    version: str | None,
    data: PostDraftInput | None,
    action: Literal["save", "publish", "unpublish"],
) -> AuthorPost:
    now = _now()
    post = {"id": post_id, "created_at": now, "status": "draft", "GSI3PK": "AUTHOR"}
    if version is not None:
        post, author = _current(table, post_id, version)
        if data is None:
            data = PostDraftInput(**author.model_dump())
        if author.slug_locked and data.slug != post["slug"]:
            raise HTTPException(409, "The URL is fixed after first publication.")
    assert data is not None
    _assert_slug_available(table, data.slug, current_id=post_id)
    revision = str(uuid4())
    post.update(
        version=revision,
        updated_at=now,
        slug=data.slug,
        GSI2PK=f"SLUG#{data.slug}",
        GSI2SK=f"POST#{post_id}",
        GSI3SK=f"UPDATED#{now}#{post_id}",
    )
    content = data.model_dump(exclude={"slug"})
    if post["status"] == "published":
        post["slug_locked"] = True
    if action == "publish":
        post.update(content, status="published", slug_locked=True, GSI1PK="PUBLISHED")
        post.setdefault("published_at", now)
        post["GSI1SK"] = f"{post['published_at']}#{post_id}"
        post.pop("draft_version", None)
        draft = None
    else:
        if action == "unpublish":
            post["status"] = "draft"
        if post["status"] == "draft":
            # Clear inline text on legacy drafts and when withdrawing a post.
            for field in (*content, "published_at", "GSI1PK", "GSI1SK"):
                post.pop(field, None)
        post["draft_version"] = revision
        draft = {"version": revision, "content": content}
    with (stage_publication(table, post_id, post) if action != "save" else nullcontext([])) as publication:
        _commit(table, post_id, version, post, draft, publication)
    return AuthorPost(
        **{**post, **content}, has_private_changes=draft is not None and post["status"] == "published"
    )


@router.get("", response_model=list[AuthorPost])
def list_author_posts(table: PostsTable, _author: AuthorIdentity) -> list[AuthorPost]:
    posts = {}
    options = {}
    while True:
        page = table.query(
            IndexName="AuthorPostsIndex",
            KeyConditionExpression=Key("GSI3PK").eq("AUTHOR"),
            ProjectionExpression="id",
            ScanIndexForward=False,
            **options,
        )
        for item in page["Items"]:
            result = _read(table, item["id"])
            if result:
                posts[item["id"]] = result[1]
        if not page.get("LastEvaluatedKey"):
            return list(posts.values())
        options["ExclusiveStartKey"] = page["LastEvaluatedKey"]


@router.post("", response_model=AuthorPost, status_code=status.HTTP_201_CREATED)
def create_draft(data: PostDraftInput, table: PostsTable, _author: AuthorIdentity) -> AuthorPost:
    return _save(table, str(uuid4()), None, data, "save")


@router.put("/{post_id}", response_model=AuthorPost)
def update_post(
    post_id: str, version: str, data: PostDraftInput, table: PostsTable, _author: AuthorIdentity
) -> AuthorPost:
    return _save(table, post_id, version, data, "save")


@router.post("/{post_id}/publish", response_model=AuthorPost)
def publish_post(
    post_id: str, version: str, table: PostsTable, _author: AuthorIdentity, data: PostDraftInput | None = None
) -> AuthorPost:
    return _save(table, post_id, version, data, "publish")


@router.post("/{post_id}/unpublish", response_model=AuthorPost)
def unpublish_post(
    post_id: str, version: str, table: PostsTable, _author: AuthorIdentity, data: PostDraftInput | None = None
) -> AuthorPost:
    return _save(table, post_id, version, data, "unpublish")


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: str, version: str, table: PostsTable, _author: AuthorIdentity) -> None:
    post, _ = _current(table, post_id, version)
    with (stage_publication(table, post_id, None) if post["status"] == "published" else nullcontext([])) as publication:
        _commit(table, post_id, version, None, None, publication)


@router.get("/release")
def release_status(table: PostsTable, _author: AuthorIdentity):
    if os.getenv("PRIVATE_EDITOR") != "true":
        return {"state": "local"}
    item = table.meta.client.get_item(
        TableName=os.environ["RELEASE_TABLE"], Key=HEAD, ConsistentRead=True
    ).get("Item")
    if not item:
        return {"state": "idle"}
    # A missing stream event or repeated startup failure cannot write its own status.
    if item["state"] == "pending" and int(datetime.now(UTC).timestamp()) - item.get("touched", 0) > 1200:
        item["state"] = "stalled"
    return {k: item[k] for k in ("release_id", "action", "state")}
