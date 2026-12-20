import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app.auth import require_author
from app.main import app
from app.routes.posts import get_posts_table
from scripts import create_local_table

PATH = "/api/author/posts"
PUBLIC = "/api/posts"
OLD = {"title": "First", "slug": "first", "excerpt": "Summary", "body_markdown": "Old text"}
NEW = dict(OLD, title="Secret title", excerpt="Secret excerpt", body_markdown="Secret body")


@pytest.fixture
def blog(monkeypatch):
    with mock_aws():
        monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
        monkeypatch.setenv("POSTS_TABLE_NAME", "test-blog")
        client = boto3.client("dynamodb")
        # Use the repository's schema, with no loopback server or AWS calls.
        with monkeypatch.context() as patch:
            patch.setattr(boto3, "client", lambda *args, **kwargs: client)
            create_local_table.main()
        table = boto3.resource("dynamodb").Table("test-blog")
        app.dependency_overrides[get_posts_table] = lambda: table
        app.dependency_overrides[require_author] = lambda: {"sub": "fixture"}
        try:
            yield TestClient(app), table
        finally:
            app.dependency_overrides.clear()


def url(post, action=""):
    return f"{PATH}/{post['id']}{action}?version={post['version']}"


def test_edit_promote_and_withdraw(blog):
    api, table = blog
    draft = api.post(PATH, json=OLD).json()
    assert api.get(PUBLIC + "/first").status_code == 404
    live = api.post(url(draft, "/publish")).json()
    saved = api.put(url(live), json=NEW).json()
    assert saved["has_private_changes"]
    assert api.get(PATH).json() == [saved]
    assert api.get(PUBLIC).json()[0]["title"] == OLD["title"]
    public = api.get(PUBLIC + "/first").json()
    assert public["body_markdown"] == OLD["body_markdown"]
    assert set(public) == {*OLD, "published_at", "id"}
    for index in ("PublishedPostsIndex", "SlugIndex", "AuthorPostsIndex"):
        assert "Secret" not in str(table.scan(IndexName=index)["Items"])
    assert api.post(url(live, "/publish")).status_code == 409
    assert api.put(url(saved), json=dict(NEW, slug="other")).status_code == 409
    promoted = api.post(url(saved, "/publish")).json()
    assert not promoted["has_private_changes"]
    assert api.get(PUBLIC).json()[0]["title"] == NEW["title"]
    assert api.get(PUBLIC + "/first").json()["body_markdown"] == NEW["body_markdown"]
    saved = api.put(url(promoted), json=OLD).json()
    pending = dict(OLD, body_markdown="Still private")
    hidden = api.post(url(saved, "/unpublish"), json=pending).json()
    assert hidden["body_markdown"] == "Still private"
    assert api.get(PATH).json() == [hidden]
    assert api.post(url(saved, "/publish")).status_code == 409
    assert api.get(PUBLIC).json() == []
    assert api.get(PUBLIC + "/first").status_code == 404
    assert api.post(PATH, json=OLD).status_code == 409
    assert api.delete(url(hidden)).status_code == 204
    assert not table.scan()["Items"]


@pytest.mark.parametrize("published", [False, True])
def test_legacy_inline_body_and_large_edits(blog, published):
    api, table = blog
    draft = api.post(PATH, json=OLD).json()
    if published:
        api.post(url(draft, "/publish"))
    key = {"PK": f"POST#{draft['id']}", "SK": "POST"}
    inline = table.get_item(Key=key)["Item"]
    inline.update(OLD)
    for field in ("version", "draft_version", "slug_locked"):
        inline.pop(field, None)
    table.delete_item(Key={**key, "SK": "DRAFT"})
    table.put_item(Item=inline)
    legacy = api.get(PATH).json()[0]
    assert legacy["version"] == "legacy"
    assert legacy["slug_locked"] == published
    large = dict(NEW, body_markdown="x" * 300_000)
    saved = api.put(url(legacy), json=large).json()
    assert api.get(PATH).json()[0]["body_markdown"] == large["body_markdown"]
    assert api.put(url(legacy), json=OLD).status_code == 409
    if published:
        assert api.get(PUBLIC + "/first").json()["title"] == OLD["title"]
    promoted = api.post(url(saved, "/publish")).json()
    assert api.put(url(promoted), json=dict(large, body_markdown="y" * 300_000)).status_code == 200
    assert api.get(PUBLIC + "/first").json()["body_markdown"] == large["body_markdown"]


def test_conflicting_save_between_read_and_publish(blog, monkeypatch):
    api, table = blog
    draft = api.post(PATH, json=OLD).json()
    live = api.post(url(draft, "/publish")).json()
    write = table.meta.client.transact_write_items

    def race(**kwargs):
        monkeypatch.setattr(table.meta.client, "transact_write_items", write)
        assert api.put(url(live), json=NEW).status_code == 200
        return write(**kwargs)

    monkeypatch.setattr(table.meta.client, "transact_write_items", race)
    assert api.post(url(live, "/publish"), json=dict(NEW, title="Stale tab")).status_code == 409
    assert api.get(PATH).json()[0]["title"] == NEW["title"]
    assert api.get(PUBLIC + "/first").json()["title"] == OLD["title"]


def test_stale_indexes_cannot_resurrect_withdrawn_text(blog, monkeypatch):
    api, table = blog
    draft = api.post(PATH, json=OLD).json()
    live = api.post(url(draft, "/publish")).json()
    assert api.post(url(live, "/unpublish")).status_code == 200
    monkeypatch.setattr(table, "query", lambda **kwargs: {"Items": [live]})
    assert api.get(PUBLIC).json() == []
    assert api.get(PUBLIC + "/first").status_code == 404


def test_static_publication(blog, monkeypatch, tmp_path):
    from app import static_site

    if not (static_site.BACKEND.parent / "frontend/node_modules/tsx").exists():
        pytest.skip("Install frontend dependencies for the local static integration test")
    api, _ = blog
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://127.0.0.1:8001")
    monkeypatch.setenv("LOCAL_STATIC_SITE", "true")
    monkeypatch.setattr(static_site, "ROOT", tmp_path)
    current = tmp_path / "current"

    def output():
        return {p.relative_to(current).as_posix(): p.read_bytes() for p in current.rglob("*") if p.is_file()}

    draft = api.post(PATH, json=OLD).json()
    assert not current.exists()
    live = api.post(url(draft, "/publish")).json()
    first = output()
    slug = "blog/first/index.html"
    assert b"First" in first["blog/index.html"]
    assert b"Old text" in first[slug]
    edit = dict(NEW, body_markdown="**private-73628**")
    saved = api.put(url(live), json=edit).json()
    assert output() == first
    assert all(b"private-73628" not in data and b"Secret" not in data for data in output().values())

    # Serve the generated release with no application server on the read path.
    from functools import partial
    from http.server import HTTPServer, SimpleHTTPRequestHandler
    from threading import Thread
    from urllib.request import urlopen

    with HTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=current)) as server:
        worker = Thread(target=server.handle_request, daemon=True)
        worker.start()
        with urlopen(f"http://127.0.0.1:{server.server_port}/blog/first/", timeout=5) as page:
            assert page.read() == first[slug]
        worker.join(timeout=5)

    def fail(posts, directory):
        (directory / "index.html").write_text("incomplete")
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(static_site, "_render", fail)
        assert api.post(url(saved, "/publish")).status_code == 503
    assert output() == first
    assert api.get(PUBLIC + "/first").json()["title"] == OLD["title"]
    promoted = api.post(url(saved, "/publish")).json()
    second = output()
    assert b"Secret title" in second["blog/index.html"]
    assert b"<title>Secret title" in second[slug]
    assert b'name="description" content="Secret excerpt"' in second[slug]
    assert b"<strong>private-73628</strong>" in second[slug]

    hidden = api.post(url(promoted, "/unpublish")).json()
    assert slug not in output()
    assert all(b"private-73628" not in data and b"Secret" not in data for data in output().values())
    live = api.post(url(hidden, "/publish")).json()
    assert api.delete(url(live)).status_code == 204
    assert slug not in output()
    assert b"Secret" not in output()["blog/index.html"]


def test_recover_committed_switch_and_reject_stale_jobs(blog, monkeypatch, tmp_path):
    from fastapi import HTTPException

    from app import static_site as site

    api, table = blog
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://127.0.0.1:8001")
    monkeypatch.setenv("LOCAL_STATIC_SITE", "true")
    monkeypatch.setattr(site, "ROOT", tmp_path)

    def render(posts, directory):
        (directory / "titles").write_text(",".join(post["title"] for post in posts))

    monkeypatch.setattr(site, "_render", render)
    titles = tmp_path / "current" / "titles"
    draft = api.post(PATH, json=OLD).json()
    live = api.post(url(draft, "/publish")).json()
    first = site.publication_status(table)["release_id"]

    def interrupt(post, action, expected):
        # Block the final rename after a successful transaction.
        pending = tmp_path / "pending"
        pending.mkdir()
        result = api.post(url(post, "/" + action), json=NEW)
        assert result.status_code == 503
        pending.rmdir()
        job = site.publication_status(table)
        assert job["state"] == "pending" and job["action"] == action
        assert titles.read_text() == expected
        assert api.get(PATH).status_code == api.get(PUBLIC).status_code == 503
        assert api.put(url(post), json=OLD).status_code == 503
        assert titles.read_text() == expected
        # Fresh CLI invocation uses only the persisted row and filesystem.
        monkeypatch.setattr("app.routes.posts.get_posts_table", lambda: table)
        monkeypatch.setattr("sys.argv", ["static_site", "--retry", job["release_id"]])
        site.main()
        inode = titles.stat().st_ino
        site.main()
        assert titles.stat().st_ino == inode
        assert site.publication_status(table)["state"] == "active"
        assert api.post(url(post, "/" + action), json=NEW).status_code == 409
        return job["release_id"]

    second = interrupt(live, "publish", OLD["title"])
    assert titles.read_text() == NEW["title"]
    with site.site_lock(), pytest.raises(HTTPException, match="Superseded"):
        site.activate(table, first)
    assert titles.read_text() == NEW["title"]
    interrupt(api.get(PATH).json()[0], "unpublish", NEW["title"])
    with site.site_lock(), pytest.raises(HTTPException, match="Superseded"):
        site.activate(table, second)
    assert titles.read_text() == ""
    assert api.get(PUBLIC + "/first").status_code == 404


def test_direct_editor_ingress(blog, monkeypatch):
    import json
    import time
    from types import SimpleNamespace

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    from app import auth
    from app.handler import handler

    api, _ = blog
    app.dependency_overrides.pop(require_author)
    monkeypatch.setenv("PRIVATE_EDITOR", "true")
    monkeypatch.setenv("COGNITO_REGION", "us-east-1")
    monkeypatch.setenv("COGNITO_USER_POOL_ID", "us-east-1_Fixture")
    monkeypatch.setenv("COGNITO_APP_CLIENT_ID", "fixture")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = SimpleNamespace(get_signing_key_from_jwt=lambda token: SimpleNamespace(key=key.public_key()))
    monkeypatch.setattr(auth, "get_jwks_client", lambda: keys)

    def invoke(**changes):
        claims = {
            "iss": "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_Fixture",
            "token_use": "access", "client_id": "fixture", "sub": "author",
            "exp": int(time.time()) + 60, "cognito:groups": ["Authors"], **changes,
        }
        token = jwt.encode(claims, key, algorithm="RS256")
        return handler({
            "version": "2.0", "rawPath": PATH, "rawQueryString": "",
            "requestContext": {"http": {"method": "POST", "path": PATH, "sourceIp": "0.0.0.0"}},
            "headers": {"authorization": f"Bearer {token}", "content-type": "application/json"},
            "body": json.dumps(NEW), "isBase64Encoded": False,
        }, None)

    for invalid in ({"token_use": "id"}, {"client_id": "other"}, {"iss": "other"}, {"exp": 1}):
        assert invoke(**invalid)["statusCode"] == 401
    for groups in (["Other"], "NotAuthors"):
        assert invoke(**{"cognito:groups": groups})["statusCode"] == 403
    result = invoke()
    assert result["statusCode"] in (200, 201)
    assert json.loads(result["body"])["status"] == "draft"
    assert api.get(PUBLIC).json() == []
