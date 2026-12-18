from datetime import UTC, datetime

import pytest
from fastapi import HTTPException

from app.routes.posts import get_published_post, list_published_posts


def post_item(*, post_id: str, slug: str, status: str) -> dict[str, str]:
    item = {
        "id": post_id,
        "title": f"Post {post_id}",
        "slug": slug,
        "excerpt": "A short summary.",
        "body_markdown": "Private notes stay private.",
        "status": status,
        "created_at": "2026-12-12T10:00:00+00:00",
        "updated_at": "2026-12-12T10:00:00+00:00",
    }
    if status == "published":
        item["published_at"] = "2026-12-12T10:00:00+00:00"
    return item


class FakeTable:
    def __init__(self, items: list[dict[str, str]]):
        self.items = items

    def get_item(self, *, Key, ConsistentRead):
        assert ConsistentRead
        return {"Item": next(item for item in self.items if Key["PK"] == "POST#" + item["id"])}

    def query(self, **_kwargs):
        return {"Items": self.items}


def test_public_listing_filters_drafts_even_if_returned_by_index():
    draft = post_item(post_id="draft", slug="private-note", status="draft")
    published = post_item(post_id="published", slug="public-note", status="published")

    result = list_published_posts(FakeTable([draft, published]), limit=20)

    assert [post.slug for post in result] == ["public-note"]


def test_public_slug_route_never_returns_draft_content():
    draft = post_item(post_id="draft", slug="private-note", status="draft")

    with pytest.raises(HTTPException) as error:
        get_published_post("private-note", FakeTable([draft]))

    assert error.value.status_code == 404


def test_public_slug_route_returns_markdown_for_published_post():
    published = post_item(post_id="published", slug="public-note", status="published")

    result = get_published_post("public-note", FakeTable([published]))

    assert result.slug == "public-note"
    assert result.body_markdown == "Private notes stay private."
    assert result.published_at == datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
