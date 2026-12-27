"""The sole optional public file. Never enumerate source objects."""

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

LIMIT = 5 * 1024 * 1024
KEY = "public/resume.pdf"


def validate(data: bytes) -> bytes:
    if (len(data) > LIMIT or not data.startswith(b"%PDF-")
            or not data.rstrip().endswith(b"%%EOF")):
        raise ValueError("Expected a complete PDF up to 5 MiB")
    reader = PdfReader(BytesIO(data), strict=True)
    if reader.is_encrypted or not reader.pages:
        raise ValueError("Expected readable PDF pages")
    return data


def local_resume(source: str) -> bytes:
    with Path(source).open("rb") as stream:
        return validate(stream.read(LIMIT + 1))


def read_version(client, bucket: str, version: str) -> bytes:
    if not version.strip() or version == "null":
        raise ValueError("Expected a pinned version")
    result = client.get_object(Bucket=bucket, Key=KEY, VersionId=version)
    with result["Body"] as stream:
        if (result["VersionId"] != version or result["ContentType"] != "application/pdf"
                or result["ContentLength"] > LIMIT or result.get("ContentEncoding")):
            raise ValueError("Unexpected resume object")
        data = stream.read(LIMIT + 1)
    if len(data) != result["ContentLength"]:
        raise ValueError("Incomplete resume")
    return validate(data)
