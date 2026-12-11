#!/usr/bin/env bash
# Build the image (pulling the pinned base), run it, check what the article claims, then rebuild after a code-only change to confirm the dependency layer comes from cache.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=python-ai-containers:check
docker build --pull -q -t "$TAG" . >/dev/null
echo "image size: $(docker image inspect "$TAG" --format '{{.Size}}' | awk '{printf "%.0f MB", $1/1000/1000}')"
echo "user in image: $(docker run --rm "$TAG" id -u)"
echo "uv in runtime image: $(docker run --rm "$TAG" sh -c 'command -v uv || echo none')"
cid=$(docker run -d -e MODEL=example-model -p 127.0.0.1:18000:8000 "$TAG")
trap 'docker rm -f "$cid" >/dev/null' EXIT
for _ in $(seq 30); do curl -sf http://127.0.0.1:18000/readyz >/dev/null && break; sleep 1; done
echo "info: $(curl -s http://127.0.0.1:18000/info)"
for _ in $(seq 40); do
  status=$(docker inspect "$cid" --format '{{.State.Health.Status}}')
  [ "$status" != starting ] && break; sleep 1
done
echo "health: $status"
# Code-only change: the dependency layer must come from cache, the code layer must not.
backup=$(mktemp)
cp app/main.py "$backup"
trap 'cp "$backup" app/main.py; rm -f "$backup"; docker rm -f "$cid" >/dev/null' EXIT
echo "# changed $(date +%s)" >> app/main.py
log=$(docker build --progress=plain -t "$TAG" . 2>&1)
deps=$(grep -A1 "uv sync --locked" <<<"$log" | grep -c CACHED || true)
code=$(grep -A1 "COPY --chown=app:app app/" <<<"$log" | grep -c CACHED || true)
echo "after a code change: deps layer cached=$([ "$deps" -gt 0 ] && echo yes || echo no), code layer cached=$([ "$code" -gt 0 ] && echo yes || echo no)"
