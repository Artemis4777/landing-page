import io
from unittest.mock import Mock

import pytest
from pypdf import PdfWriter

from app.resume import LIMIT, read_version, validate


def blank_pdf(width=100):
    writer = PdfWriter()
    writer.add_blank_page(width, 100)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("data", [
    b"", b"html", b"%PDF-1.4\n%%EOF", blank_pdf()[:-10], b"x" * (LIMIT + 1),
])
def test_invalid(data):
    with pytest.raises(Exception):
        validate(data)


def test_bad_response():
    data = blank_pdf()
    for change in [
        {"VersionId": "other"}, {"ContentLength": len(data) + 1},
        {"ContentType": "text/html"}, {"ContentEncoding": "gzip"},
    ]:
        client = Mock()
        result = dict(VersionId="pin", ContentType="application/pdf",
                      Body=io.BytesIO(data), ContentLength=len(data))
        client.get_object.return_value = {**result, **change}
        with pytest.raises(ValueError):
            read_version(client, "source", "pin")
        assert result["Body"].closed


def test_reader_policy():
    from pathlib import Path

    infra = Path(__file__).parents[2] / "infra"
    template = (infra / "runner.yaml").read_text()
    assert template.count("Action: s3:") == 1
    assert "Action: s3:GetObjectVersion" in template
    assert "Resource: !Sub '${PublicSources.Arn}/public/resume.pdf'" in template
    assert "s3:VersionId: !Ref ResumeVersion" in template
    for flag in ("BlockPublicAcls", "BlockPublicPolicy", "IgnorePublicAcls", "RestrictPublicBuckets"):
        assert f"{flag}: true" in template
    for stack in ("editor", "backend", "reader"):
        assert "s3:" not in (infra / f"{stack}.yaml").read_text().lower()


def test_static_archive(tmp_path):
    from app.reader_artifact import artifact

    (tmp_path / "blog").mkdir()
    for name in ("index.html", "blog/index.html", "site.css"):
        (tmp_path / name).write_bytes(b"fixture")
    pdf = tmp_path / "resume.pdf"
    pdf.write_bytes(blank_pdf())
    original = artifact(tmp_path)
    pdf.touch()
    assert artifact(tmp_path) == original
    pdf.write_bytes(blank_pdf(200))
    assert artifact(tmp_path) != original
    (tmp_path / "other.pdf").write_bytes(blank_pdf())
    with pytest.raises(ValueError, match="Unexpected release file"):
        artifact(tmp_path)
