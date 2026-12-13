from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PostDraftInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    excerpt: str | None = Field(default=None, max_length=500)
    body_markdown: str = Field(min_length=1, max_length=500_000)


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
