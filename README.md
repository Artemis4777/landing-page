# Personal Site and Blog

A personal landing page and blog designed to make writing and publishing posts a useful journaling practice.

[Whole-site architecture and staging checklist](infra/README.md#whole-site-architecture)

Local development supports Markdown editing and mock author sign-in. The AWS target is text-only. Hosted sign-in and delivery still need staging verification.

## Direction

- Next.js frontend for the public site and private authoring area.
- FastAPI backend for application behavior and the content API.
- DynamoDB on-demand for posts and metadata.
- Direct Lambda invocation from the private editor, with Cognito for private author sign-in.
- AWS for hosting and managed infrastructure, provisioned with CloudFormation.
- Markdown as the initial post format; images are deferred for this rehearsal.
- Drafts stay private. Posts become public only when explicitly published.

The [public reader rehearsal](docs/amplify-reader.md) targets prebuilt static pages on Amplify Gen 3. When enabled, the [publishing runner](docs/runner.md) reacts to DynamoDB Streams and uses SQS to recheck in-flight builds. Both event mappings default to off. Local publishing remains independent. See the [private editor rehearsal](docs/private-editor.md) for the separate gated app.

The optional [Resume](docs/resume.md) is part of the static release.

The backend CloudFormation templates and initial deployment steps are in [infra/README.md](infra/README.md).

## Run locally

Start DynamoDB Local and the backend from `backend/`:

```bash
cd backend
docker compose up -d dynamodb-local
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export AWS_ACCESS_KEY_ID="local"
export AWS_SECRET_ACCESS_KEY="local"
export AWS_DEFAULT_REGION="us-east-1"
export POSTS_TABLE_NAME="blog-posts-local"
export DYNAMODB_ENDPOINT_URL="http://localhost:8001"
export LOCAL_AUTHOR_MODE="true"
export CORS_ALLOWED_ORIGINS="http://localhost:3000"
python scripts/create_local_table.py
uvicorn app.main:app --reload --port 8000
```

In another terminal, start the frontend from `frontend/`:

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open <http://localhost:3000> for the landing page, <http://localhost:3000/blog> for the blog, or <http://localhost:3000/author/sign-in> to write locally. The author page supports Markdown drafts, preview, publish, and unpublish. See [backend setup notes](backend/README.md) for local author mode details; it is guarded by the local DynamoDB endpoint and is not used in AWS.

## Project state

Use [docs/project-plan.md](docs/project-plan.md) for settled decisions, open questions, scope, and the execution checklist. Keep `AGENTS.md` focused on instructions for coding agents.
