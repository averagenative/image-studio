#!/usr/bin/env bash
# Launch the image-studio ComfyUI container (rootless Podman, GPU passthrough).
# Standalone from any project. Host port 8200 -> container 8188.
#   studio-up.sh                      (loopback only, default)
#   COMFY_BIND=0.0.0.0 studio-up.sh   (LAN access, e.g. from phone — no auth)
set -euo pipefail

IMAGE="docker.io/yanwk/comfyui-boot:cu126-slim"
CONTAINER="image-studio-comfyui"
BIND="${COMFY_BIND:-127.0.0.1}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$ROOT"/{models,output,input,user,custom_nodes}

if podman container exists "$CONTAINER"; then
  echo "Container '$CONTAINER' already exists. Stop it with: studio-down.sh" >&2
  exit 1
fi

echo "Starting $CONTAINER -> http://$BIND:8200"
[ "$BIND" != "127.0.0.1" ] && echo "WARNING: ComfyUI has no auth; anyone on the LAN can use the GPU." >&2

exec podman run --rm -d \
  --name "$CONTAINER" \
  --device nvidia.com/gpu=all \
  --security-opt=label=disable \
  --security-opt=seccomp=unconfined \
  -p "$BIND:8200:8188" \
  -v "$ROOT/models:/root/ComfyUI/models:Z" \
  -v "$ROOT/output:/root/ComfyUI/output:Z" \
  -v "$ROOT/input:/root/ComfyUI/input:Z" \
  -v "$ROOT/custom_nodes:/root/ComfyUI/custom_nodes:Z" \
  -v "$ROOT/user:/root/ComfyUI/user:Z" \
  "$IMAGE"
