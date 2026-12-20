import os
import secrets
from functools import lru_cache
from typing import Annotated, Any
from urllib.parse import urlparse

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

bearer_scheme = HTTPBearer(auto_error=False)


def local_author_mode_enabled() -> bool:
    if os.getenv("PRIVATE_EDITOR") == "true" or os.getenv("LOCAL_AUTHOR_MODE", "").lower() != "true":
        return False
    endpoint = urlparse(os.getenv("DYNAMODB_ENDPOINT_URL", ""))
    return endpoint.scheme in {"http", "https"} and endpoint.hostname in {
        "localhost",
        "127.0.0.1",
        "::1",
    }


LOCAL_AUTHOR_TOKEN = secrets.token_urlsafe(32)


@lru_cache(maxsize=1)
def get_jwks_client() -> PyJWKClient:
    region = os.getenv("COGNITO_REGION", "")
    user_pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    if not region or not user_pool_id:
        raise RuntimeError("COGNITO_REGION and COGNITO_USER_POOL_ID must be configured.")
    jwks_url = f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}/.well-known/jwks.json"
    return PyJWKClient(jwks_url)


def require_author(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign-in is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if local_author_mode_enabled():
        if not secrets.compare_digest(credentials.credentials, LOCAL_AUTHOR_TOKEN):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid local author session.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return {"sub": "local-author", "cognito:groups": ["Authors"], "token_use": "access"}

    region = os.getenv("COGNITO_REGION", "")
    user_pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    client_id = os.getenv("COGNITO_APP_CLIENT_ID", "")
    if not region or not user_pool_id or not client_id:
        raise RuntimeError("Cognito environment configuration is incomplete.")

    issuer = f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}"
    try:
        signing_key = get_jwks_client().get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired sign-in token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if claims.get("token_use") != "access" or claims.get("client_id") != client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid sign-in token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    groups = claims.get("cognito:groups")
    if not isinstance(groups, list) or "Authors" not in groups:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Author access is required.")

    return claims
