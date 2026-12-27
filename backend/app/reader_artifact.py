"""Only the static renderer's output, with reproducible ZIP metadata."""

import base64
import hashlib
import io
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from app.resume import validate


def artifact(directory: Path) -> tuple[bytes, str]:
    buffer = io.BytesIO()
    required = {"index.html", "blog/index.html", "site.css"}
    with ZipFile(buffer, "w") as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_symlink():
                raise ValueError("Unexpected link in release")
            if path.is_dir():
                continue
            name = path.relative_to(directory).as_posix()
            if name == "resume.pdf":
                validate(path.read_bytes())
            elif name not in required and not re.fullmatch(
                r"blog/[a-z0-9]+(?:-[a-z0-9]+)*/index\.html", name
            ):
                raise ValueError("Unexpected release file")
            required.discard(name)
            archive.writestr(
                ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED
            )
    if required:
        raise ValueError("Incomplete release")
    data = buffer.getvalue()
    return data, base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
