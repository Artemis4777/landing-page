# Local static publishing proof

Use fake posts in a fresh local table. Follow the [local setup](../README.md#run-locally)
with Node 22 or later, frontend dev dependencies installed, and a POSIX filesystem.
Keep the Next.js editor on localhost:3000. In the configured backend shell, before
starting FastAPI, run

```sh
export LOCAL_STATIC_SITE=true
python -m app.static_site
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another shell from backend/ run

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory .local-site/current
```

Serve **only current**. Its parent holds staging and previous versions including
withdrawn posts. Keep the symlink path in the command so each request follows
the current version. Use one API process and no other writers.

1. Sign in locally at http://localhost:3000/author/sign-in. Save a draft and
   publish it. Check http://127.0.0.1:8080/blog/ and click the title.
2. Save private edits. Reload without browser cache to check that the original
   remains. Publish changes to update the title, description and body.
3. Stop FastAPI and Next.js. Browse the static pages again. Restart both and
   sign back in. Unpublish or delete the published post and check the listing
   and the old URL (404).
4. Run `pytest -q` with backend dev dependencies installed. The static integration
   test uses Moto and skips if frontend dependencies are missing.

Save draft never builds. Public changes render a complete candidate from
published rows plus the proposed change. A build failure leaves the saved
revision and current files intact. Fix the renderer and retry the same action.
A conditional write conflict discards the candidate. After the transaction,
one symlink rename switches the site. Database and filesystem are separate.
If a crash or switch error leaves them out of sync, stop the servers, repair
filesystem access, rerun `python -m app.static_site` and restart. This also
refreshes styles or rebuilds after running with the flag off. Old release
directories accumulate privately and can be discarded with the test workspace.

This proof uses local sign-in. Hosted authentication, CDN caches and invalidation,
distributed publication, rollback and recovery still need separate verification.
