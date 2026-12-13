import pytest
from pydantic import ValidationError

from app.schemas.author_posts import PostDraftInput


def valid_post(**overrides):
    values = {
        "title": "A note",
        "slug": "a-note",
        "excerpt": None,
        "body_markdown": "Hello, world.",
    }
    values.update(overrides)
    return PostDraftInput(**values)


def test_post_body_is_limited_by_encoded_byte_size():
    assert len(valid_post(body_markdown="é" * 150_000).body_markdown.encode("utf-8")) == 300_000

    with pytest.raises(ValidationError, match="300 KB or smaller"):
        valid_post(body_markdown="é" * 150_001)


def test_slug_must_use_lowercase_hyphenated_format():
    with pytest.raises(ValidationError):
        valid_post(slug="My Post")
