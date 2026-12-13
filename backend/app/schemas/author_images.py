from typing import Literal

from pydantic import BaseModel, Field

AllowedImageType = Literal["image/jpeg", "image/png", "image/webp", "image/gif"]
MAX_IMAGE_BYTES = 10_000_000


class ImageUploadRequest(BaseModel):
    content_type: AllowedImageType
    size_bytes: int = Field(ge=1, le=MAX_IMAGE_BYTES)


class ImageUploadTicket(BaseModel):
    storage_key: str
    public_url: str
    upload_url: str
    fields: dict[str, str]
    expires_in: int
