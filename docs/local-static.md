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

## Recovery drill

Save draft never builds or switches files. Publish, unpublish and published
delete render a full immutable candidate first. The post transaction also
conditionally replaces one private `SITE/PUBLICATION` row with the latest job
(action, post ID and release directory ID). The durable status comes from
comparing that ID with the actual `current` symlink. No acknowledgement write
is needed after rename. The API and CLI share a POSIX lock on one machine.

* **Freeze** by stopping author requests and FastAPI. Keep serving the old
  complete release unless withdrawal is urgent, in which case stop the
  static server too. Leave the database, lock file and release directories
  intact. Never bypass the freeze by turning off static mode.
* **Inspect** with `python -m app.static_site --status` in the same backend
  environment. Before commit, build failures or conflicts leave the previous
  job and site intact. Reload and check the post before resubmitting.
  `untracked` means no recorded job yet. Initialize as above.
* **Restart** with the same persistent table and directory. A pending switch
  returns 503 on post reads and writes, including Save draft. Copy any
  unsaved form text. Repair permissions or space, then run
  `python -m app.static_site --retry RELEASE_ID` using the intended
  `release_id` from status. This works across process restarts. An active
  ID is a no-op and an obsolete ID is refused. Recheck status and the
  listing, individual URL and withdrawal 404 before reopening the editor.
  Sign in again after API restart.
* **Rebuild** with `python -m app.static_site` if files are missing or damaged.
  This creates a fresh job from committed public rows only. Use it before
  serving after any period with static mode disabled. **Roll back** a bad
  renderer by restoring known-good renderer code and rebuilding. For a
  content correction explicitly publish corrected text or withdraw the
  post. Never point at an older directory that may include withdrawn text.

Keep old and orphaned directories private. Discard them with the fake
workspace. Status checks identity only, without detecting disk corruption.
This is process recovery for a single local table and filesystem. It assumes
cooperating writers and intact storage. Hosted delivery would need its own
conditional activation and visibility checks, cache handling and retention
policy. No distributed locking, power-loss guarantee or hosted verification.

### Local verification on this change

* Backend `pytest -q` with Moto and the real renderer passed 17/17.
* Frontend `npm run test:e2e` with system Chromium passed 3/3 on rerun
  after an initial editor load timeout. TypeScript and editor ESLint passed.
* A separate Chromium run used Continue locally, FastAPI and a loopback
  Moto server. Draft save preserved the published page. A blocked switch
  showed an error and preserved the previous page. Two CLI retries activated
  the revision once. Unpublish returned the static URL to 404.
* With withdrawal blocked after commit, stopping FastAPI left the static
  URL at 200. Restart returned 503 for the post list until CLI recovery,
  then the list was empty and the static URL returned 404.
