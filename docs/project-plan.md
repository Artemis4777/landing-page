# Personal Site and Blog — Project Plan

**Status:** DynamoDB public reads and Cognito-protected author API implemented; UI and AWS deployment remain
**Updated:** December 12, 2026

## Purpose

Build a personal landing page and blog that makes writing and publishing posts a useful journaling practice. Optimize for a low-friction authoring and publishing workflow, not for showcasing architecture.

## Current repository state

- The frontend is a Next.js App Router starter. The home page currently displays the status of a FastAPI health endpoint.
- The backend is a FastAPI application with public published-post reads, Cognito-protected author post routes, Pydantic response schemas, and a Mangum Lambda handler.
- The API is wired for DynamoDB, and a local DynamoDB service/table initializer is included. AWS resources, a Cognito user pool, the sign-in UI, image uploads, and blog screens are not implemented yet.
- The starter frontend uses Next.js 16.1.6. We can upgrade it to a version that fits the selected hosting approach.

## Settled decisions

- The site includes a blog.
- Keep the Python FastAPI backend.
- Use DynamoDB on-demand for posts and metadata; use S3 for images.
- Use AWS for application infrastructure; provision it with CloudFormation.
- Use Markdown as the initial post format.
- Posts support images, including insertion from the authoring interface.
- Drafts are private. Only an explicit publish action makes a post public.
- No comments, tags/categories, scheduled publishing, or RSS feed in the MVP.
- Do not execute arbitrary JavaScript or MDX stored in blog posts.
- LLMs may help draft posts. Start with Markdown copy/paste or import into a private draft; no MCP server is needed for the MVP.

## Working architecture

- **Frontend:** Next.js for the public landing/blog pages and private authoring UI.
- **API:** FastAPI is the application boundary for reading published content and managing author content.
- **Database:** Amazon DynamoDB on-demand.
- **Authentication:** Amazon Cognito, configured for a private author account rather than public registration.
- **Images:** Amazon S3. The API will authorize uploads with time-limited upload URLs.
- **Compute/API:** API Gateway + AWS Lambda, running the FastAPI application through Mangum.

### DynamoDB access patterns

- Store one post per item with `PK=POST#<id>` and `SK=POST`.
- List published posts through `PublishedPostsIndex` (`GSI1PK=PUBLISHED`, `GSI1SK=<published_at>#<id>`), newest first. Drafts omit these index keys.
- Resolve slugs through `SlugIndex` (`GSI2PK=SLUG#<slug>`, `GSI2SK=POST#<id>`). The public route returns only items whose status is `published`; author routes will check for slug conflicts before saving.
- List author posts through `AuthorPostsIndex` (`GSI3PK=AUTHOR`, `GSI3SK=UPDATED#<updated_at>#<id>`).
- **Infrastructure:** CloudFormation.

### Rendering and hosting

These are separate choices from having distinct URLs for posts: both a static SPA and a server-rendered app can have `/blog` and `/blog/<slug>` pages.

- **Current recommendation:** hybrid Next.js rendering, with public post pages rendered with their content and metadata, and client-side behavior for the private editor. The precise frontend host remains open.
- **Valid alternative:** Next.js static export on S3 + CloudFront, with the browser fetching post data from FastAPI. This avoids a Next.js server and can show new posts immediately, but the initial HTML lacks post content, so initial loading, search indexing, link previews, and not-found status handling need more care.
- **Another option:** generate static post pages and automatically rebuild after publish. This keeps pages CDN-served, but adds a publish-to-build workflow.

The user has not committed to a rendering or frontend hosting choice. Keep application boundaries portable until that decision is made. Upgrade Next.js as needed after choosing the host.

## MVP acceptance criteria

- Visitors can browse the landing page, a list of published posts, and individual post pages.
- Public responses and pages never reveal drafts.
- The author can sign in, create/edit a Markdown draft, preview it, upload/insert images, and publish or unpublish it.
- Publishing a post requires no code change. Prefer visibility without rebuilding the frontend; an automated rebuild is acceptable if static generation is selected and the workflow stays simple.
- Post pages have readable formatting and appropriate metadata.
- Local setup, authoring, publishing, and recovery steps are documented.

## Execution checklist

### 1. Finish the product and hosting decisions

- [ ] Choose the frontend rendering/hosting model: hybrid Next.js on Amplify, static SPA on S3 + CloudFront, or static generation with automated rebuild.
- [ ] Choose AWS region and review expected baseline cost and recovery needs for DynamoDB, Lambda, S3, and hosting.
- [ ] Choose Cognito sign-in flow for the single author account.
- [ ] Decide the Markdown editor experience: preview, formatting shortcuts, and image insertion behavior.

### 2. Define the content contract and local workflow

- [x] Define a post record with stable ID, title, unique slug, Markdown body, status, and created/updated/published timestamps.
- [ ] Define image references, alt text, optional captions, file-size/type limits, and deletion behavior.
- [x] Choose DynamoDB on-demand and S3 for application data and images.
- [x] Define DynamoDB public read access patterns and local development workflow.
- [ ] Keep the post API contract independent from the Next.js rendering choice.

### 3. Build backend persistence and privacy rules

- [x] Add DynamoDB persistence for public post reads; draft items are excluded from the public listing index.
- [ ] Verify draft isolation and published-post reads during implementation review.
- [x] Add authenticated author routes for draft creation/editing, publishing, unpublishing, and deletion.
- [x] Verify Cognito access tokens and require membership in the private `Authors` group.
- [ ] Add safe image upload authorization and persist image references.

### 4. Build the frontend

- [ ] Replace the health-check demo with the personal landing page.
- [ ] Build the blog index and individual post pages.
- [ ] Add the private author sign-in and post list.
- [ ] Add a Markdown editor with preview, image insertion, save-draft, publish, and unpublish actions.
- [ ] Ensure published content is visible with the selected hosting/revalidation strategy.

### 5. Provision and deploy AWS resources

- [ ] Add CloudFormation for DynamoDB, API Gateway/Lambda, Cognito, S3, logs, backups, and the selected frontend host.
- [ ] Set up separate development and production configuration without committing secrets.
- [ ] Deploy and verify public/private access rules.
- [ ] Document independent recovery for database data and S3 images.

### 6. Make the project maintainable

- [ ] Update README with local setup and the real publishing workflow.
- [ ] Keep `AGENTS.md` focused on coding-agent guidance.
- [ ] Add a writing guide or repo skill only if repeated LLM drafting workflows would benefit from one.
- [ ] Consider an MCP adapter over the FastAPI API only if direct LLM drafting/publishing becomes a recurring need. Keep draft-save and publish separate; require explicit author control for publication.

## Open decisions

1. Frontend rendering/hosting model.
2. DynamoDB access patterns, AWS region, and corresponding cost/recovery plan.
3. Cognito sign-in flow.
4. Markdown editor interaction details.

## Deferred

- MCP tools for content drafting or publishing.
- Interactive demo blocks, arbitrary embedded code, comments, tags, scheduled publishing, and RSS.
- Multiple authors, public registration, and complex editorial workflows.

## Decision log

- **2026-12-12:** Blog is part of the scope; FastAPI is retained; AWS is the infrastructure direction; Markdown is the MVP content format; drafts remain private until published; image support is in the MVP.
- **2026-12-12:** MCP is deferred. Start with LLM-authored Markdown saved through the normal private editor; preserve a clean API boundary so an MCP adapter can be added later.
- **2026-12-12:** Next.js version is flexible and may be upgraded for the chosen hosting approach.
- **2026-12-12:** Use DynamoDB on-demand for post data, S3 for images, API Gateway + Lambda for the FastAPI API, and Cognito for private author sign-in. This replaces the earlier PostgreSQL/RDS choice.
- **2026-12-12:** Implemented public published-post reads, Cognito-protected author post routes, a local DynamoDB service, and a local table initializer. Image upload and frontend authoring remain outstanding.
