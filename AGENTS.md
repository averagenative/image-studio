# AGENTS.md

Instructions for AI coding agents working in this repo. Keep changes small,
runnable, and in the existing style.

## What this is

A local image-generation studio: a ComfyUI container (FLUX.1 via GGUF) + an nginx
gallery, glued by `generate.py`. Read [README.md](README.md) first — the "How it
works" section is the architecture in one diagram. The whole system's contract is:
**a PNG plus a `<png-name>.json` sidecar land in `output/`, and the gallery shows
them.** Preserve that contract.

## Map

| Path              | Role                                                                 |
|-------------------|----------------------------------------------------------------------|
| `generate.py`     | The client. Builds ComfyUI API graphs, POSTs them, writes sidecars.  |
| `eval.py`         | Runs a fixed benchmark prompt set across models (quality comparison).|
| `check_updates.py`| Read-only HF API check for newer GGUF image models vs. installed.    |
| `studio-*.sh`     | Start/stop the ComfyUI container (`image-studio-comfyui`, port 8200).|
| `gallery-*.sh`    | Start/stop the nginx gallery (`image-studio-gallery`, port 8202).    |
| `gallery/index.html` | The entire gallery UI — one static file, polls `/list/` every 4s. |
| `gallery/nginx.conf` | Serves the page + JSON dir listing of `output/`.                  |
| `setup.sh`        | Fetches the GGUF node + FLUX.1 dev models (gitignored).              |

`models/`, `output/`, `input/`, `user/`, `custom_nodes/` are **gitignored** and
must never be committed (multi-GB binaries / per-machine state).

## Conventions

- **`generate.py` is standard-library only.** No pip dependencies. Keep it that
  way — it must run on a bare `python3`.
- **Models are a registry.** `MODELS` maps a `--model` name to a builder function
  that returns `(graph_dict, save_node_id)`. A ComfyUI graph is a dict of nodes
  keyed by string id; inputs reference other nodes as `["node_id", output_index]`.
- **Comments go on their own lines**, not trailing/indented inside dense code.
- Match the existing bash style: `set -euo pipefail`, `ROOT="$(cd ... && pwd)"`,
  idempotent "skip if exists" guards.
- **Quality over speed.** Defaults should favor output quality (more steps, higher
  quant) over wall-clock. `generate.py:flux_unet_name()` auto-picks the best quant
  present — don't hardcode a quant filename.
- **Keep current.** When adding/evaluating models, lean on `check_updates.py` (what's
  new) and `eval.py` (benchmark it). Adding a model is the common task (below).
- **No CI / GitHub Actions.** This project is intentionally local-only and CI is
  not wanted — do not add `.github/workflows`. Verify changes by running them.

## How to run / verify a change

```bash
./setup.sh                      # once, if models aren't present
./studio-up.sh && ./gallery-up.sh
# wait for the API:
until curl -sf http://127.0.0.1:8200/system_stats >/dev/null; do sleep 1; done
python3 generate.py "a smoke-test prompt" --steps 12
```

Then confirm the PNG and its sidecar appear in `output/` and in the gallery feed:

```bash
curl -s http://127.0.0.1:8202/list/ | python3 -m json.tool | head
```

Inspect available ComfyUI nodes / model file names (useful when wiring a new
model) via the object info API:

```bash
curl -s http://127.0.0.1:8200/object_info | python3 -c "import sys,json;\
 d=json.load(sys.stdin); print([n for n in d if 'GGUF' in n])"
```

## Adding a model (the common task)

1. Add the download to `setup.sh` (correct `models/<subdir>/`).
2. Write a builder `def my_model(prompt, neg, seed, steps, w, h): ... return graph, "save"`.
3. Register it in `MODELS`.
4. **Restart the container** (`./studio-down.sh && ./studio-up.sh`) — ComfyUI only
   scans `models/` at startup; new files are invisible until then.
5. Confirm the loader nodes see the files via `/object_info` before generating.

## Gotchas

- **First generation per session ≈ 90 s** (model load). Not a hang.
- **One GPU at a time** — 8 GB won't host this plus another heavy job.
- **FLUX VAE is license-gated** upstream; `setup.sh` uses the ungated `ffxvs/vae-flux`
  mirror. If a download yields a ~4 KB file, it hit a gated/redirect page — find an
  ungated source rather than committing the broken file.
- ComfyUI errors surface through the `/history` API; `generate.py` prints them to
  stderr. A loader/KSampler error almost always means a missing or misnamed model
  file under `models/`.
