#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
# Build only tracked files from the named revision. Never include local drafts.
git archive "${1:-HEAD}" backend/app backend/Runner.Dockerfile backend/runner.lock frontend |
  docker build --platform linux/amd64 --provenance=false -t reader-worker -f backend/Runner.Dockerfile -
docker run --rm --network none --read-only --tmpfs /tmp --user 10001:10001 \
  --entrypoint python reader-worker -c '
from pathlib import Path
from tempfile import TemporaryDirectory
import awslambdaric
import botocore.session
from app.runner import handler
from app.reader_artifact import artifact
from app.static_site import _render
botocore.session.get_session().get_service_model("amplifygen3")
with TemporaryDirectory() as tmp:
    path = Path(tmp)
    _render([], path)
    print(artifact(path)[1])
'
