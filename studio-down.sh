#!/usr/bin/env bash
# Stop and remove the image-studio ComfyUI container.
set -euo pipefail
CONTAINER="image-studio-comfyui"
if ! podman container exists "$CONTAINER"; then
  echo "Container '$CONTAINER' not running — nothing to do."
  exit 0
fi
podman stop "$CONTAINER"
