from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials

from app import auth
from app.routes.auth import create_local_session


def test_local_author_mode_requires_explicit_flag_and_loopback_database(monkeypatch):
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8001")
    assert auth.local_author_mode_enabled()

    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "https://dynamodb.us-east-1.amazonaws.com")
    assert not auth.local_author_mode_enabled()

    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8001")
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "false")
    assert not auth.local_author_mode_enabled()


def test_local_author_token_is_accepted_only_in_local_mode(monkeypatch):
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://127.0.0.1:8001")
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=auth.LOCAL_AUTHOR_TOKEN)

    claims = auth.require_author(credentials)

    assert claims["sub"] == "local-author"
    assert "Authors" in claims["cognito:groups"]

    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "https://dynamodb.us-east-1.amazonaws.com")
    with pytest.raises(RuntimeError, match="Cognito environment configuration"):
        auth.require_author(credentials)


def test_local_author_token_rejects_wrong_token(monkeypatch):
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8001")
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="not-the-token")

    with pytest.raises(HTTPException) as error:
        auth.require_author(credentials)

    assert error.value.status_code == 401


def test_local_session_is_only_issued_to_loopback_clients(monkeypatch):
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8001")
    response = Response()
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))

    session = create_local_session(request, response)

    assert session.access_token == auth.LOCAL_AUTHOR_TOKEN
    assert response.headers["cache-control"] == "no-store"

    remote_request = SimpleNamespace(client=SimpleNamespace(host="192.168.1.20"))
    with pytest.raises(HTTPException) as error:
        create_local_session(remote_request, Response())
    assert error.value.status_code == 403


def test_local_session_endpoint_is_hidden_when_local_mode_is_disabled(monkeypatch):
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "false")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8001")
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))

    with pytest.raises(HTTPException) as error:
        create_local_session(request, Response())
    assert error.value.status_code == 404
