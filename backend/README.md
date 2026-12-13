# Landing Page API (Backend)

FastAPI application served by Mangum for AWS Lambda. Public routes read published Markdown posts from DynamoDB. Author routes validate Cognito access tokens and allow the `Authors` group to manage posts.

## Run locally (recommended for development)

Use this when developing or when the frontend needs to talk to the API (e.g. `NEXT_PUBLIC_API_URL=http://localhost:8000`). You get a normal HTTP server and a local DynamoDB instance.

From the `backend/` directory, start DynamoDB Local:

```bash
docker compose up -d dynamodb-local
```

Create the local table, then start the API:

```bash
pip install -r requirements.txt
export AWS_ACCESS_KEY_ID="local"
export AWS_SECRET_ACCESS_KEY="local"
export AWS_DEFAULT_REGION="us-east-1"
export POSTS_TABLE_NAME="blog-posts-local"
export DYNAMODB_ENDPOINT_URL="http://localhost:8001"
export LOCAL_AUTHOR_MODE="true"
export CORS_ALLOWED_ORIGINS="http://localhost:3000"
python scripts/create_local_table.py
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API: <http://localhost:8000>
- OpenAPI docs: <http://localhost:8000/docs>
- Example: `curl http://localhost:8000/health`
- Published posts: <http://localhost:8000/api/posts>

Local AWS credentials and the local endpoint are for development only. Never use them in AWS or commit real secrets. The local DynamoDB table is disposable; CloudFormation will define the deployed table and its indexes.

`LOCAL_AUTHOR_MODE=true` enables a mock author sign-in only when `DYNAMODB_ENDPOINT_URL` points to `localhost`, `127.0.0.1`, or `::1`, and sign-in requests come from a loopback client. Run the API bound to `127.0.0.1` as shown above. The API issues a random in-memory token for local author actions; restarting the API signs the local session out. Deployed environments must omit this setting and use Cognito.

## Run backend tests

The focused privacy, local-auth, and content-validation tests do not require AWS or Docker:

```bash
pip install -r requirements-dev.txt
pytest
```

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
