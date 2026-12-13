import os
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

bearer_scheme = HTTPBearer(auto_error=False)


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
            options={"verify_aud": False},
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

    if "Authors" not in claims.get("cognito:groups", []):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Author access is required.")

    return claims
