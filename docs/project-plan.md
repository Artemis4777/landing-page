# Personal Site and Blog — Project Plan

**Status:** Public pages and local mock author drafting/publishing are implemented; Cognito sign-in, image insertion, and AWS deployment remain
**Updated:** December 12, 2026

## Purpose

Build a personal landing page and blog that makes writing and publishing posts a useful journaling practice. Optimize for a low-friction authoring and publishing workflow, not for showcasing architecture.

## Current repository state

- [Local static publishing proof](local-static.md) connects the editor to an optional HTML and CSS build. The public hosting rehearsal uses Amplify Gen 3.
- Local publication recovery records the intended release with the post transaction and checks it against the served directory. See the [recovery drill](local-static.md#recovery-drill).

- The frontend has a personal landing page, public blog listing, individual post pages, safe Markdown rendering, a local mock sign-in page, and a Markdown author editor with preview and publish controls. Production Cognito sign-in remains.
- The backend is a FastAPI application with public published-post reads, Cognito-protected author post routes, Pydantic response schemas, and a Mangum Lambda handler.
- The API is wired for DynamoDB, and a local DynamoDB service/table initializer is included. Local mock author sign-in is enabled only when explicitly configured with a loopback DynamoDB endpoint. The text-only Lambda stack has no public ingress or image resources. No stacks have been deployed. Image insertion remains.
- The frontend uses Next.js 16.5.1. See the [private editor rehearsal](private-editor.md) for the Gen 3 split.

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

- **Frontend:** Static public reader and separate gated Next.js editor on Amplify Gen 3 Basic.
- **API:** FastAPI is the application boundary for reading published content and managing author content.
- **Database:** Amazon DynamoDB on-demand.
- **Authentication:** Amazon Cognito, configured for a private author account rather than public registration.
- **Images:** Private Amazon S3 bucket with short-lived upload forms and CloudFront delivery.
- **Compute/API:** Same-origin editor routes invoke a private FastAPI Lambda through Mangum.

### DynamoDB access patterns

- Store one post per item with `PK=POST#<id>` and `SK=POST`.
- List published posts through `PublishedPostsIndex` (`GSI1PK=PUBLISHED`, `GSI1SK=<published_at>#<id>`), newest first. Drafts omit these index keys.
- Resolve slugs through `SlugIndex` (`GSI2PK=SLUG#<slug>`, `GSI2SK=POST#<id>`). The public route returns only items whose status is `published`; author routes will check for slug conflicts before saving.
- List author posts through `AuthorPostsIndex` (`GSI3PK=AUTHOR`, `GSI3SK=UPDATED#<updated_at>#<id>`).
- **Infrastructure:** CloudFormation.

### Rendering and hosting

The public reader uses prebuilt static HTML, CSS and an optional [Resume PDF](resume.md) from one pinned private S3 object version. The
[Amplify Gen 3 rehearsal](amplify-reader.md) covers infrastructure,
manual promotion and recovery with fakes. The [separate runner](runner.md) pulls durable release intent and journals promotion. A filtered DynamoDB stream wakes a private Lambda with delayed SQS checks for pending deployments and transient read failures. Operator recovery remains available. Live verification remains open. Private editor hosting is separate.

## MVP acceptance criteria

- Visitors can browse the landing page, a list of published posts, and individual post pages.
- Public responses and pages never reveal drafts.
- The author can sign in, create/edit a Markdown draft, preview it, upload/insert images, and publish or unpublish it.
- Publishing a post requires no code change. Prefer visibility without rebuilding the frontend; an automated rebuild is acceptable if static generation is selected and the workflow stays simple.
- Post pages have readable formatting and appropriate metadata.
- Local setup, authoring, publishing, and recovery steps are documented.

## Execution checklist

### First pull request checkpoint

Open the first implementation PR once a clean local setup supports the core writing loop: sign in as the author, create and edit a draft, preview Markdown, publish and unpublish, and confirm that public pages show only published posts. Keep AWS deployment, custom domain, DNS, and image insertion secondary to this locally reviewable milestone.

### 1. Finish the product and hosting decisions

- [x] Choose separate static reader and private editor apps.
- [ ] Choose AWS region and review expected baseline cost and recovery needs for DynamoDB, Lambda, S3, and hosting.
- [ ] Choose Cognito sign-in flow for the single author account.
- [ ] Decide the Markdown editor experience: preview, formatting shortcuts, and image insertion behavior.

### 2. Define the content contract and local workflow

- [x] Define a post record with stable ID, title, unique slug, Markdown body, status, and created/updated/published timestamps.
- [x] Set initial image MIME-type and upload-size limits; drafts can reference uploaded image URLs in Markdown.
- [ ] Decide alt text/caption editing and image cleanup behavior.
- [x] Choose DynamoDB on-demand and S3 for application data and images.
- [x] Define DynamoDB public read access patterns and local development workflow.
- [ ] Keep the post API contract independent from the Next.js rendering choice.

### 3. Build backend persistence and privacy rules

- [x] Add DynamoDB persistence for public post reads; draft items are excluded from the public listing index.
- [x] Verify draft isolation and published-post reads with focused backend tests.
- [x] Keep one private edit per published post. Preserve the public URL and last published text until explicit promotion. Unpublish and save the current edit in one transaction.
- [x] Add authenticated author routes for draft creation/editing, publishing, unpublishing, and deletion.
- [x] Verify Cognito access tokens and require membership in the private `Authors` group.
- [x] Add Cognito-protected S3 upload tickets for supported image types with a 10 MB limit.
- [ ] Verify upload and public image delivery in a deployed environment.
- [ ] Add image insertion and reference persistence through the authoring interface.

### 4. Build the frontend

- [x] Replace the health-check demo with the personal landing page.
- [x] Build the blog index and individual post pages with safely rendered Markdown.
- [x] Add local-only mock author sign-in and private post list/editor.
- [ ] Connect the production author sign-in UI to Cognito.
- [ ] Add image insertion to the Markdown editor.
- [x] Add Markdown preview, save-draft, publish, and unpublish actions.
- [ ] Ensure published content is visible with the selected hosting/revalidation strategy.

### 5. Provision and deploy AWS resources

- [x] Draft CloudFormation for ECR, DynamoDB, private Lambda, Cognito, logs, backups and separate hosting apps.
- [ ] Add CloudFormation for the selected frontend host, custom domain, and DNS.
- [ ] Set up separate development and production configuration without committing secrets.
- [ ] Deploy and verify public/private access rules.
- [ ] Document independent recovery for database data and S3 images.

### 6. Make the project maintainable

- [x] Document local frontend/backend setup; update with the real publishing workflow after the author UI is complete.
- [ ] Keep `AGENTS.md` focused on coding-agent guidance.
- [ ] Add a writing guide or repo skill only if repeated LLM drafting workflows would benefit from one.
- [ ] Consider an MCP adapter over the FastAPI API only if direct LLM drafting/publishing becomes a recurring need. Keep draft-save and publish separate; require explicit author control for publication.

## Open decisions

1. Frontend rendering/hosting model and AWS region/cost/recovery plan.
2. Markdown editor interaction details.

## Deferred

- MCP tools for content drafting or publishing.
- Add a single Playwright browser test for the author draft/publish flow after production sign-in or image insertion is implemented. Skip a full cross-browser or visual-regression suite for the MVP.
- Interactive demo blocks, arbitrary embedded code, comments, tags, scheduled publishing, and RSS.
- Multiple authors, public registration, and complex editorial workflows.

## Decision log

- **2026-12-12:** Blog is part of the scope; FastAPI is retained; AWS is the infrastructure direction; Markdown is the MVP content format; drafts remain private until published; image support is in the MVP.
- **2026-12-12:** MCP is deferred. Start with LLM-authored Markdown saved through the normal private editor; preserve a clean API boundary so an MCP adapter can be added later.
- **2026-12-12:** Next.js version is flexible and may be upgraded for the chosen hosting approach.
- **2026-12-12:** Use DynamoDB on-demand for post data, S3 for images, API Gateway + Lambda for the FastAPI API, and Cognito for private author sign-in. This replaces the earlier PostgreSQL/RDS choice.
- **2026-12-12:** Implemented public published-post reads, Cognito-protected author post routes, S3 upload tickets, a local DynamoDB service, and a local table initializer. Added a local-only mock author session, Markdown editor, and public landing/blog pages. Drafted ECR and backend CloudFormation stacks, including private S3 and CloudFront image delivery. Local image insertion and AWS deployment remain outstanding.
