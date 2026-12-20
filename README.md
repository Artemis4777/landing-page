# Personal Site and Blog

A personal landing page and blog designed to make writing and publishing posts a useful journaling practice.

The project is under development. The frontend now has a personal landing page, public blog pages, and a Markdown author editor with Cognito sign-in and a local-only mock sign-in. The backend has public published-post routes, Cognito-protected post management, and image upload tickets backed by DynamoDB and S3. Live Cognito verification, deployment, and image insertion in the editor remain outstanding.

## Direction

- Next.js frontend for the public site and private authoring area.
- FastAPI backend for application behavior and the content API.
- DynamoDB on-demand for posts and metadata; S3 for images.
- Direct Lambda invocation from the private editor, with Cognito for private author sign-in.
- AWS for hosting and managed infrastructure, provisioned with CloudFormation.
- Markdown as the initial post format; image upload is part of the MVP.
- Drafts stay private. Posts become public only when explicitly published.

The [public reader rehearsal](docs/amplify-reader.md) targets prebuilt static pages on Amplify Gen 3. A separate [publishing runner](docs/runner.md) pulls hosted release intent. Local publishing remains independent. See the [private editor rehearsal](docs/private-editor.md) for the separate gated app. AWS staging remains pending.

The backend CloudFormation templates and initial deployment steps are in [infra/README.md](infra/README.md). The AWS stacks have not been deployed.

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
