# Landing Page API (Backend)

FastAPI application served by Mangum for AWS Lambda. Read-only, stateless API.

## Run locally (recommended for development)

Use this when developing or when the frontend needs to talk to the API (e.g. `NEXT_PUBLIC_API_URL=http://localhost:8000`). You get a normal HTTP server.

From the `backend/` directory:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API: <http://localhost:8000>
- OpenAPI docs: <http://localhost:8000/docs>
- Example: `curl http://localhost:8000/health`

## Docker (Lambda-compatible image)

The image runs the **Lambda runtime**, not a plain HTTP server. You cannot open `http://localhost:9000/health` in a browser. Use Docker to verify the Lambda deployment path; use **uvicorn** for day-to-day local development and for the frontend.

Build and run:

```bash
docker build -t landing-api .
docker run -p 9000:8080 landing-api
```

To invoke the function, send a POST to the Runtime Interface Emulator with an **API Gateway HTTP API (v2)** event as the body. Example (health check):

```bash
curl -X POST "http://localhost:9000/2015-03-31/functions/function/invocations" \
  -H "Content-Type: application/json" \
  -d '{
    "version": "2.0",
    "routeKey": "$default",
    "rawPath": "/health",
    "rawQueryString": "",
    "headers": {},
    "requestContext": {
      "accountId": "123456789012",
      "apiId": "local",
      "domainName": "localhost",
      "http": {
        "method": "GET",
        "path": "/health",
        "protocol": "HTTP/1.1",
        "sourceIp": "127.0.0.1",
        "userAgent": "curl"
      },
      "requestId": "local",
      "routeKey": "$default",
      "stage": "$default",
      "time": "01/Jan/2020:00:00:00 +0000",
      "timeEpoch": 1577836800000
    },
    "isBase64Encoded": false
  }'
```

The response body will contain the Lambda result (including status code and body) wrapped in the RIE format.

## Lambda handler

For AWS Lambda, set the handler to **`app.handler.handler`**. The Mangum adapter in `app/handler.py` wraps the FastAPI app and handles API Gateway HTTP API events.
