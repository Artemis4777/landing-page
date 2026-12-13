from datetime import datetime
from functools import lru_cache
import os
from typing import Annotated, Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, HTTPException, Query

from app.schemas.posts import PublishedPost, PublishedPostSummary

router = APIRouter(prefix="/api/posts", tags=["posts"])


@lru_cache(maxsize=1)
def get_posts_table() -> Any:
    table_name = os.getenv("POSTS_TABLE_NAME", "")
    if not table_name:
        raise RuntimeError("POSTS_TABLE_NAME must be configured.")

    endpoint_url = os.getenv("DYNAMODB_ENDPOINT_URL")
    dynamodb = boto3.resource("dynamodb", endpoint_url=endpoint_url or None)
    return dynamodb.Table(table_name)


def _summary(item: dict[str, Any]) -> PublishedPostSummary:
    return PublishedPostSummary(
        id=item["id"],
        title=item["title"],
        slug=item["slug"],
        excerpt=item.get("excerpt"),
        published_at=datetime.fromisoformat(item["published_at"]),
    )


@router.get("", response_model=list[PublishedPostSummary])
def list_published_posts(
    table: Annotated[Any, Depends(get_posts_table)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[PublishedPostSummary]:
    try:
        response = table.query(
            IndexName="PublishedPostsIndex",
            KeyConditionExpression=Key("GSI1PK").eq("PUBLISHED"),
            ScanIndexForward=False,
            Limit=limit,
        )
    except ClientError as exc:
        raise HTTPException(status_code=503, detail="Post service is unavailable.") from exc
    return [
        _summary(item)
        for item in response.get("Items", [])
        if item.get("status") == "published"
    ]


@router.get("/{slug}", response_model=PublishedPost)
def get_published_post(
    slug: str,
    table: Annotated[Any, Depends(get_posts_table)],
) -> PublishedPost:
    try:
        response = table.query(
            IndexName="SlugIndex",
            KeyConditionExpression=Key("GSI2PK").eq(f"SLUG#{slug}"),
            Limit=1,
        )
    except ClientError as exc:
        raise HTTPException(status_code=503, detail="Post service is unavailable.") from exc

    items = response.get("Items", [])
    if not items or items[0].get("status") != "published":
        raise HTTPException(status_code=404, detail="Post not found.")
    item = items[0]
    return PublishedPost(**_summary(item).model_dump(), body_markdown=item["body_markdown"])
