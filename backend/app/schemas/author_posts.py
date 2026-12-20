from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PostDraftInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    excerpt: str | None = Field(default=None, max_length=500)
    body_markdown: str = Field(min_length=1)

    @field_validator("body_markdown")
    @classmethod
    def body_fits_in_a_dynamodb_item(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 300_000:
            raise ValueError("Markdown body must be 300 KB or smaller.")
        return value


class AuthorPost(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    title: str
    slug: str
    excerpt: str | None
    body_markdown: str
    status: Literal["draft", "published"]
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None
    version: str = "legacy"
    has_private_changes: bool = False
    slug_locked: bool = False
