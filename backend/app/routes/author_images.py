import os
from functools import lru_cache
from typing import Annotated, Any
from uuid import uuid4

import boto3
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import require_author
from app.schemas.author_images import ImageUploadRequest, ImageUploadTicket, MAX_IMAGE_BYTES

router = APIRouter(prefix="/api/author/images", tags=["author images"])
AuthorIdentity = Annotated[dict[str, Any], Depends(require_author)]
EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
UPLOAD_URL_TTL_SECONDS = 300


@lru_cache(maxsize=1)
def get_s3_client() -> Any:
    return boto3.client("s3")


@router.post("/upload-url", response_model=ImageUploadTicket, status_code=status.HTTP_201_CREATED)
def create_image_upload_ticket(
    request: ImageUploadRequest,
    _author: AuthorIdentity,
    s3: Annotated[Any, Depends(get_s3_client)],
) -> ImageUploadTicket:
    bucket_name = os.getenv("IMAGES_BUCKET_NAME", "")
    images_base_url = os.getenv("IMAGES_BASE_URL", "").rstrip("/")
    if not bucket_name or not images_base_url:
        raise RuntimeError("Image storage configuration is incomplete.")

    extension = EXTENSIONS[request.content_type]
    storage_key = f"images/{uuid4()}{extension}"
    try:
        post = s3.generate_presigned_post(
            Bucket=bucket_name,
            Key=storage_key,
            Fields={"Content-Type": request.content_type},
            Conditions=[
                {"Content-Type": request.content_type},
                ["content-length-range", 1, request.size_bytes + 50_000],
            ],
            ExpiresIn=UPLOAD_URL_TTL_SECONDS,
        )
    except ClientError as exc:
        raise HTTPException(status_code=503, detail="Could not prepare the image upload.") from exc

    return ImageUploadTicket(
        storage_key=storage_key,
        public_url=f"{images_base_url}/{storage_key}",
        upload_url=post["url"],
        fields=post["fields"],
        expires_in=UPLOAD_URL_TTL_SECONDS,
    )
