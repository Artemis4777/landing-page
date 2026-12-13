import ipaddress

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.auth import LOCAL_AUTHOR_TOKEN, local_author_mode_enabled
from app.schemas.auth import LocalSessionResponse

router = APIRouter(prefix="/api/auth", tags=["author sign-in"])


@router.post("/local-session", response_model=LocalSessionResponse)
def create_local_session(request: Request, response: Response) -> LocalSessionResponse:
    if not local_author_mode_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    client_host = request.client.host if request.client else ""
    try:
        client_ip = ipaddress.ip_address(client_host)
        mapped_ip = client_ip.ipv4_mapped if isinstance(client_ip, ipaddress.IPv6Address) else None
        is_loopback = client_ip.is_loopback or bool(mapped_ip and mapped_ip.is_loopback)
    except ValueError:
        is_loopback = False
    if not is_loopback:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Local sign-in is only available from this device.",
        )
    response.headers["Cache-Control"] = "no-store"
    return LocalSessionResponse(access_token=LOCAL_AUTHOR_TOKEN)
