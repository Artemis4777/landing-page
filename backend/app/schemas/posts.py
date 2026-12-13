from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PublishedPostSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    slug: str
    excerpt: str | None
    published_at: datetime


class PublishedPost(PublishedPostSummary):
    body_markdown: str
