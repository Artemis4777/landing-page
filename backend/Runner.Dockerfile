FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS renderer
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
WORKDIR /site/backend
COPY backend/runner.lock .
RUN pip install --no-cache-dir --only-binary=:all: -r runner.lock
COPY --from=renderer /usr/local/bin/node /usr/local/bin/
COPY frontend /site/frontend
COPY backend/app app
WORKDIR /site/frontend
RUN --mount=type=bind,from=renderer,source=/usr/local/lib/node_modules/npm,target=/npm \
    node /npm/bin/npm-cli.js ci --include=dev --no-audit --no-fund --cache=/tmp/npm \
    && rm -rf /tmp/npm node_modules/@next/swc-* \
    && chmod -R a+rX /site
WORKDIR /site/backend
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["app.runner.handler"]
