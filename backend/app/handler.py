from mangum import Mangum

from app.main import app


async def private_api(scope, receive, send):
    try:
        await app(scope, receive, send)
    except Exception:
        # Mangum logs unhandled exceptions. Strip validation input and SDK details.
        raise RuntimeError("Editor request failed") from None


handler = Mangum(private_api, lifespan="off")
