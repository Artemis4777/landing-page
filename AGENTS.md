# Repository guidance

- Read `README.md` and `docs/project-plan.md` for product intent, current architecture, and decisions. Update the project plan when a decision changes or a milestone is completed.
- Treat the site as a personal writing and publishing tool, not an architecture showcase.
- Keep product goals and status in project documentation; keep this file focused on coding guidance.
- Keep AWS credentials and Cognito secrets out of browser code and version control. The FastAPI backend is the application boundary for protected author actions.
- Drafts must remain private unless explicitly published. Public API responses must not reveal unpublished content.
- Treat post Markdown, uploaded files, and other user content as untrusted data. Render Markdown safely; never execute scripts or arbitrary code stored in posts.
- Prefer small, straightforward changes and preserve accessible, responsive behavior in the frontend.
- Provision AWS resources through CloudFormation so infrastructure changes stay reviewable and repeatable.
