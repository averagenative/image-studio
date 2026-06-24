#!/usr/bin/env bash
# One-time setup: fetch the ComfyUI-GGUF custom node and the FLUX.1 dev model set.
# Models and custom nodes are gitignored (huge/binary), so a fresh clone needs this.
# Idempotent — re-running skips anything already present. ~12 GB of downloads.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

mkdir -p models/{unet,clip,vae} custom_nodes output input user

echo "==> ComfyUI-GGUF custom node"
if [ ! -d custom_nodes/ComfyUI-GGUF ]; then
  git clone --depth 1 https://github.com/city96/ComfyUI-GGUF.git custom_nodes/ComfyUI-GGUF
else
  echo "    already present"
fi

dl() {  # dl <url> <dest>
  local url="$1" dst="$2"
  if [ -s "$dst" ]; then echo "    skip $(basename "$dst") (exists)"; return; fi
  echo "    fetch $(basename "$dst")"
  curl -L -C - --retry 4 --retry-delay 5 -o "$dst" "$url"
}

# Quality-leaning default. Set FLUX_QUANT=Q4_K_S for a lighter/faster install on
# tight 8 GB cards, or Q8_0 for max quality. generate.py auto-uses the best present.
FLUX_QUANT="${FLUX_QUANT:-Q6_K}"
echo "==> FLUX.1 dev model set (quant: $FLUX_QUANT, ~12-15 GB total)"
dl "https://huggingface.co/city96/FLUX.1-dev-gguf/resolve/main/flux1-dev-${FLUX_QUANT}.gguf"  "models/unet/flux1-dev-${FLUX_QUANT}.gguf"
dl https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/main/t5xxl_fp8_e4m3fn.safetensors models/clip/t5xxl_fp8_e4m3fn.safetensors
dl https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/main/clip_l.safetensors   models/clip/clip_l.safetensors
# Official FLUX VAE is license-gated; this is a working ungated mirror (same weights).
dl https://huggingface.co/ffxvs/vae-flux/resolve/main/ae.safetensors                          models/vae/ae.safetensors

echo
echo "Done. Now:  ./studio-up.sh && ./gallery-up.sh"
echo "Then:       python3 generate.py \"a test prompt\""
