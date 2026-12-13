from datetime import datetime, timezone
from typing import Annotated, Any
from uuid import uuid4

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import require_author
from app.routes.posts import get_posts_table
from app.schemas.author_posts import AuthorPost, PostDraftInput

router = APIRouter(prefix="/api/author/posts", tags=["author posts"])
AuthorIdentity = Annotated[dict[str, Any], Depends(require_author)]
PostsTable = Annotated[Any, Depends(get_posts_table)]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _post_from_item(item: dict[str, Any]) -> AuthorPost:
    return AuthorPost(**item)


def _assert_slug_available(table: Any, slug: str, current_id: str | None = None) -> None:
    result = table.query(
        IndexName="SlugIndex",
        KeyConditionExpression=Key("GSI2PK").eq(f"SLUG#{slug}"),
        Limit=5,
    )
    if any(item.get("id") != current_id for item in result.get("Items", [])):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That post URL is already in use.")


@router.get("", response_model=list[AuthorPost])
def list_author_posts(table: PostsTable, _author: AuthorIdentity) -> list[AuthorPost]:
    result = table.query(
        IndexName="AuthorPostsIndex",
        KeyConditionExpression=Key("GSI3PK").eq("AUTHOR"),
        ScanIndexForward=False,
    )
    return [_post_from_item(item) for item in result.get("Items", [])]


@router.post("", response_model=AuthorPost, status_code=status.HTTP_201_CREATED)
def create_draft(data: PostDraftInput, table: PostsTable, _author: AuthorIdentity) -> AuthorPost:
    _assert_slug_available(table, data.slug)
    post_id = str(uuid4())
    now = _now()
    item = {
        "PK": f"POST#{post_id}",
        "SK": "POST",
        "id": post_id,
        "title": data.title,
        "slug": data.slug,
        "excerpt": data.excerpt,
        "body_markdown": data.body_markdown,
        "status": "draft",
        "created_at": now,
        "updated_at": now,
        "GSI2PK": f"SLUG#{data.slug}",
        "GSI2SK": f"POST#{post_id}",
        "GSI3PK": "AUTHOR",
        "GSI3SK": f"UPDATED#{now}#{post_id}",
    }
    try:
        table.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
    except ClientError as exc:
        raise HTTPException(status_code=503, detail="Could not save the draft.") from exc
    return _post_from_item(item)


@router.put("/{post_id}", response_model=AuthorPost)
def update_draft(
    post_id: str,
    data: PostDraftInput,
    table: PostsTable,
    _author: AuthorIdentity,
) -> AuthorPost:
    _assert_slug_available(table, data.slug, current_id=post_id)
    now = _now()
    try:
        response = table.update_item(
            Key={"PK": f"POST#{post_id}", "SK": "POST"},
            UpdateExpression=(
                "SET #title = :title, slug = :slug, excerpt = :excerpt, "
                "body_markdown = :body, updated_at = :updated, "
                "GSI2PK = :slug_key, GSI2SK = :post_key, GSI3SK = :author_sort"
            ),
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#title": "title"},
            ExpressionAttributeValues={
                ":title": data.title,
                ":slug": data.slug,
                ":excerpt": data.excerpt,
                ":body": data.body_markdown,
                ":updated": now,
                ":slug_key": f"SLUG#{data.slug}",
                ":post_key": f"POST#{post_id}",
                ":author_sort": f"UPDATED#{now}#{post_id}",
            },
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise HTTPException(status_code=404, detail="Post not found.") from exc
        raise HTTPException(status_code=503, detail="Could not save the post.") from exc
    return _post_from_item(response["Attributes"])


@router.post("/{post_id}/publish", response_model=AuthorPost)
def publish_post(post_id: str, table: PostsTable, _author: AuthorIdentity) -> AuthorPost:
    now = _now()
    try:
        response = table.update_item(
            Key={"PK": f"POST#{post_id}", "SK": "POST"},
            UpdateExpression=(
                "SET #status = :published, published_at = :published_at, updated_at = :updated, "
                "GSI1PK = :published_key, GSI1SK = :published_sort, GSI3SK = :author_sort"
            ),
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":published": "published",
                ":published_at": now,
                ":updated": now,
                ":published_key": "PUBLISHED",
                ":published_sort": f"{now}#{post_id}",
                ":author_sort": f"UPDATED#{now}#{post_id}",
            },
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise HTTPException(status_code=404, detail="Post not found.") from exc
        raise HTTPException(status_code=503, detail="Could not publish the post.") from exc
    return _post_from_item(response["Attributes"])


@router.post("/{post_id}/unpublish", response_model=AuthorPost)
def unpublish_post(post_id: str, table: PostsTable, _author: AuthorIdentity) -> AuthorPost:
    now = _now()
    try:
        response = table.update_item(
            Key={"PK": f"POST#{post_id}", "SK": "POST"},
            UpdateExpression=(
                "SET #status = :draft, updated_at = :updated, GSI3SK = :author_sort "
                "REMOVE published_at, GSI1PK, GSI1SK"
            ),
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":draft": "draft",
                ":updated": now,
                ":author_sort": f"UPDATED#{now}#{post_id}",
            },
            ReturnValues="ALL_NEW",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise HTTPException(status_code=404, detail="Post not found.") from exc
        raise HTTPException(status_code=503, detail="Could not unpublish the post.") from exc
    return _post_from_item(response["Attributes"])


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: str, table: PostsTable, _author: AuthorIdentity) -> None:
    try:
        table.delete_item(
            Key={"PK": f"POST#{post_id}", "SK": "POST"},
            ConditionExpression="attribute_exists(PK)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise HTTPException(status_code=404, detail="Post not found.") from exc
        raise HTTPException(status_code=503, detail="Could not delete the post.") from exc
