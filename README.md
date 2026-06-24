# image-studio

A small, **self-hosted local image studio**: text-to-image generation and
image manipulation (img2img) running entirely on your own GPU via
[ComfyUI](https://github.com/comfyanonymous/ComfyUI) + [FLUX.1](https://blackforestlabs.ai/),
with a **self-populating web gallery** that fills in as you generate.

No cloud, no API keys, no per-image cost. Built and tested on Fedora with a
single 8 GB NVIDIA GPU (RTX 4060 Laptop), rootless Podman, and quantized (GGUF)
models so everything fits.

```
python3 generate.py "a neon ramen stall in the rain, cinematic"
#  -> output/flux-dev_00001_.png   (and it appears in the gallery within seconds)
```

---

## How it works

Two containers and a tiny Python client, wired through a shared `output/` folder:

```
                         generate.py
                     (builds a ComfyUI graph,
                      POSTs it, writes a sidecar)
                              │  HTTP :8200
                              ▼
   ┌──────────────────────────────────────────┐
   │  image-studio-comfyui  (ComfyUI + FLUX)   │   GPU
   │  loads GGUF model, samples, saves PNG ────┼──► output/  ◄─┐
   └──────────────────────────────────────────┘               │ shared
                                                               │ volume
   ┌──────────────────────────────────────────┐               │
   │  image-studio-gallery  (nginx)            │   serves      │
   │  /list/  -> JSON dir listing of output/ ──┼──── reads ────┘
   │  /img/   -> the PNGs + .json sidecars     │
   └──────────────────────────────────────────┘
                              ▲  HTTP :8202
                              │
                     browser auto-refreshes
                     every 4s, newest first
```

1. **`generate.py`** builds a ComfyUI API workflow (a JSON node graph) for your
   prompt and `POST`s it to the ComfyUI container on port **8200**. It then polls
   the `/history` API for the result and writes a small `<image>.png.json`
   **sidecar** next to the output recording the prompt/seed/params.
2. **ComfyUI** (`image-studio-comfyui`) runs the graph on the GPU — loads the
   FLUX.1 GGUF model, encodes the prompt, samples, decodes, and saves a PNG into
   the shared `output/` directory.
3. **The gallery** (`image-studio-gallery`, just nginx) serves a static page on
   port **8202**. The page fetches `/list/` (nginx's JSON directory listing of
   `output/`), sorts newest-first, and renders each PNG with its sidecar caption.
   It re-polls every 4 seconds, so new images appear on their own — no backend,
   no database, no websockets.

Why this shape: the gallery has **zero application code** (nginx + one static
HTML file), the generator is a single dependency-free Python script, and the only
contract between them is "PNG + JSON sidecar land in `output/`." Easy to reason
about, easy to extend.

### Models

FLUX.1 dev is run as a **GGUF quantization** (`Q4_K_S`) via the
[ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) custom node, with the T5
text encoder in fp8. That's what makes a 12B-parameter model fit on 8 GB with
CPU offload. FLUX uses `cfg = 1.0` + a `FluxGuidance` node and has no real
negative prompt — describe what you *do* want.

| `--model`     | Status    | Notes                                              |
|---------------|-----------|----------------------------------------------------|
| `flux-dev`    | **ready** | the default; great quality, ~30–90 s/image on 8 GB |
| `qwen-image`  | planned   | needs Qwen-Image GGUF + Qwen2.5-VL text encoder    |
| `flux2-klein` | planned   | needs FLUX.2-klein-4B GGUF + Qwen3-4B text encoder |

---

## Requirements

- Linux with **rootless Podman** (or Docker — swap the runtime in the scripts).
- An **NVIDIA GPU** with the container toolkit set up via **CDI**
  (`--device nvidia.com/gpu=all`). 8 GB VRAM is enough for FLUX.1 GGUF.
- `git`, `curl`, `python3` on the host. The Python client uses only the stdlib.
- ~15 GB free disk for the models.

The ComfyUI image used is [`yanwk/comfyui-boot:cu126-slim`](https://hub.docker.com/r/yanwk/comfyui-boot).

---

## Setup

```bash
git clone https://github.com/averagenative/image-studio.git
cd image-studio
./setup.sh            # fetches the GGUF node + FLUX.1 dev models (~12 GB, one time)
./studio-up.sh        # start ComfyUI  (host :8200)
./gallery-up.sh       # start gallery  (host :8202)
```

Open the gallery at <http://127.0.0.1:8202> (or `http://<your-lan-ip>:8202` from
another device on your network).

---

## Usage

### Generate from a prompt

```bash
python3 generate.py "PROMPT"                           # 1024x1024
python3 generate.py "PROMPT" --seed 42 --count 4       # four variations
python3 generate.py "PROMPT" --width 1216 --height 832 # landscape (keep ~1 MP)
python3 generate.py "PROMPT" --steps 28                # a touch cleaner / slower
```

### Manipulate an existing image (img2img)

```bash
python3 generate.py "what it should become" \
    --image /path/to/photo.png --denoise 0.65
```

- `--image` accepts any path (copied into `input/`) or a name already in `input/`.
- `--denoise` is the transform strength: **0.4–0.5** subtle restyle · **0.6–0.7**
  clear transformation · **0.8+** mostly reinvented from the prompt.

Outputs land in `output/` and show up in the gallery automatically.

---

## Quality over speed

Defaults lean toward quality: 28 sampling steps, and `generate.py` auto-selects
the **highest-quality FLUX quant present** in `models/unet/` (`Q8_0` > `Q6_K` >
… > `Q4_K_S`). To upgrade quality, just download a bigger quant and it's used
automatically — no code change:

```bash
FLUX_QUANT=Q6_K ./setup.sh      # pull a higher-quality quant; generate.py picks it up
```

Bigger quants use more VRAM (more CPU offload on 8 GB) and run slower — that's the
intended trade.

## Keeping up with new models

Image models move fast. Two helpers keep the studio current:

```bash
python3 check_updates.py     # read-only: asks Hugging Face what's new among GGUF
                             # image models, flags which tracked ones you have
python3 eval.py              # run a fixed benchmark prompt set across your models;
                             # results land in the gallery tagged eval-<model>-<case>
python3 eval.py --models flux-dev --steps 32   # eval one model at higher quality
```

`check_updates.py` is safe to run on a schedule (e.g. monthly via cron) so new
releases don't slip by. When one looks worth adopting: add its files to
`setup.sh`, write a builder in `generate.py`, register it in `MODELS`, restart,
then `eval.py` it against the bench.

## Scripts

| Script             | What it does                                            |
|--------------------|---------------------------------------------------------|
| `setup.sh`         | One-time: fetch GGUF node + FLUX.1 dev models           |
| `studio-up.sh`     | Start ComfyUI — host **:8200** → container 8188         |
| `studio-down.sh`   | Stop ComfyUI                                             |
| `gallery-up.sh`    | Start the gallery (nginx) — host **:8202**              |
| `gallery-down.sh`  | Stop the gallery                                        |
| `generate.py`      | Queue a generation/edit + write the gallery sidecar     |
| `eval.py`          | Benchmark prompt set across models for comparison       |
| `check_updates.py` | Report newer GGUF image-model releases vs. installed    |

`COMFY_BIND=0.0.0.0 ./studio-up.sh` exposes ComfyUI on the LAN (no auth — home
networks only). The gallery binds `0.0.0.0` by default so you can view it from
your phone.

---

## Notes & gotchas

- **First generation of a session ≈ 90 s** — that includes the one-time model
  load + offload. Later images are much faster. Not a hang.
- **New model files need a container restart** — ComfyUI scans `models/` at
  startup. After adding a checkpoint/encoder: `./studio-down.sh && ./studio-up.sh`.
- **FLUX VAE is license-gated** upstream; `setup.sh` pulls a working ungated
  mirror (`ffxvs/vae-flux`, identical weights).
- **One GPU at a time** — don't run another heavy ComfyUI/training job alongside
  it; 8 GB won't host two.
- `models/`, `output/`, `input/`, `user/`, `custom_nodes/` are **gitignored**
  (huge/binary/per-machine). `setup.sh` reconstructs the first and last.

See [AGENTS.md](AGENTS.md) for instructions aimed at AI coding agents.

## License

MIT — see [LICENSE](LICENSE). Note the underlying models (FLUX.1 dev, etc.) carry
their own licenses; check before any commercial use.
