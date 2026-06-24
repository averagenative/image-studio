#!/usr/bin/env bash
# Serve the self-populating gallery (nginx) over the output/ dir.
# Host port 8202 -> container 80. Default binds 0.0.0.0 (LAN-visible, no auth).
set -euo pipefail
CONTAINER="image-studio-gallery"
BIND="${GALLERY_BIND:-0.0.0.0}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if podman container exists "$CONTAINER"; then
  echo "Container '$CONTAINER' already exists. Stop it with: gallery-down.sh" >&2
  exit 1
fi

echo "Serving gallery -> http://$BIND:8202  (LAN: http://192.168.88.68:8202)"
exec podman run --rm -d \
  --name "$CONTAINER" \
  --security-opt=label=disable \
  -p "$BIND:8202:80" \
  -v "$ROOT/gallery/nginx.conf:/etc/nginx/conf.d/default.conf:ro" \
  -v "$ROOT/gallery/index.html:/srv/gallery/index.html:ro" \
  -v "$ROOT/output:/srv/output:ro" \
  docker.io/library/nginx:alpine
