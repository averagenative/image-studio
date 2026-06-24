#!/usr/bin/env python3
"""image-studio — queue a text-to-image generation on the local ComfyUI and
write a JSON sidecar so the gallery can show the prompt/params.

Usage:
  generate.py "a prompt"                       # FLUX.1 dev, 1024x1024
  generate.py "a prompt" --model flux-dev --seed 42 --steps 24 --count 3
  generate.py "a prompt" --width 1216 --height 832    # landscape

Models are registered in MODELS below. flux-dev is the proven default;
qwen-image and flux2-klein are wired but bleeding-edge (see README).
"""
import argparse, glob, json, os, sys, time, urllib.request, uuid

HOST = "http://127.0.0.1:8200"
ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(ROOT, "output")
INPUT_DIR = os.path.join(ROOT, "input")

def flux_unet_name():
    """Pick the installed FLUX unet, preferring the highest-quality quant present.
    Lets a higher-quant download be a drop-in quality upgrade (quality > speed)."""
    order = ["Q8_0", "Q6_K", "Q5_K_M", "Q5_K_S", "Q4_K_M", "Q4_K_S"]
    files = [os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "models", "unet", "flux1-dev-*.gguf"))]
    for q in order:
        for f in files:
            if q in f:
                return f
    return files[0] if files else "flux1-dev-Q4_K_S.gguf"

# ---- per-model graph builders --------------------------------------------
# Each returns (graph_dict, save_node_id). Files referenced must exist under models/.

def flux_dev(prompt, neg, seed, steps, w, h):
    return {
        "unet": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": flux_unet_name()}},
        "clip": {"class_type": "DualCLIPLoader", "inputs": {
            "clip_name1": "t5xxl_fp8_e4m3fn.safetensors",
            "clip_name2": "clip_l.safetensors", "type": "flux"}},
        "vae":  {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "pos":  {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "guid": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["pos", 0], "guidance": 3.5}},
        "negt": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["clip", 0]}},
        "negz": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["negt", 0]}},
        "lat":  {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "samp": {"class_type": "KSampler", "inputs": {
            "model": ["unet", 0], "positive": ["guid", 0], "negative": ["negz", 0],
            "latent_image": ["lat", 0], "seed": seed, "steps": steps, "cfg": 1.0,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "dec":  {"class_type": "VAEDecode", "inputs": {"samples": ["samp", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["dec", 0], "filename_prefix": "flux-dev"}},
    }, "save"

def flux_dev_i2i(prompt, neg, seed, steps, w, h, image, denoise):
    """FLUX.1 dev img2img / manipulation: keep an input image's structure, restyle it."""
    return {
        "unet": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": flux_unet_name()}},
        "clip": {"class_type": "DualCLIPLoader", "inputs": {
            "clip_name1": "t5xxl_fp8_e4m3fn.safetensors",
            "clip_name2": "clip_l.safetensors", "type": "flux"}},
        "vae":  {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "load": {"class_type": "LoadImage", "inputs": {"image": image}},
        "scale":{"class_type": "ImageScale", "inputs": {"image": ["load", 0],
            "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}},
        "enc":  {"class_type": "VAEEncode", "inputs": {"pixels": ["scale", 0], "vae": ["vae", 0]}},
        "pos":  {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "guid": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["pos", 0], "guidance": 3.5}},
        "negt": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["clip", 0]}},
        "negz": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["negt", 0]}},
        "samp": {"class_type": "KSampler", "inputs": {
            "model": ["unet", 0], "positive": ["guid", 0], "negative": ["negz", 0],
            "latent_image": ["enc", 0], "seed": seed, "steps": steps, "cfg": 1.0,
            "sampler_name": "euler", "scheduler": "simple", "denoise": denoise}},
        "dec":  {"class_type": "VAEDecode", "inputs": {"samples": ["samp", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["dec", 0], "filename_prefix": "flux-edit"}},
    }, "save"

MODELS = {
    "flux-dev": flux_dev,
    # "qwen-image": qwen_image,     # added once its encoders are downloaded
    # "flux2-klein": flux2_klein,
}

def queue(graph):
    cid = str(uuid.uuid4())
    body = json.dumps({"prompt": graph, "client_id": cid}).encode()
    req = urllib.request.Request(f"{HOST}/prompt", data=body, headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req))["prompt_id"]
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode()[:1200], file=sys.stderr); sys.exit(1)

def wait(pid):
    for _ in range(1200):
        time.sleep(1)
        h = json.load(urllib.request.urlopen(f"{HOST}/history/{pid}"))
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                print("ERROR:", json.dumps(st.get("messages", st))[:1500], file=sys.stderr); return []
            return [im for o in h[pid]["outputs"].values() for im in o.get("images", [])]
    print("timed out", file=sys.stderr); return []

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt")
    ap.add_argument("--model", default="flux-dev", choices=list(MODELS))
    ap.add_argument("--neg", default="")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=28)  # quality-leaning default
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--image", help="input image for manipulation (img2img); a path or a name in input/")
    ap.add_argument("--denoise", type=float, default=0.65,
                    help="img2img strength: lower=closer to input, higher=more transformed")
    a = ap.parse_args()

    # For manipulation, stage the input image into input/ so ComfyUI's LoadImage can read it.
    image_name = None
    if a.image:
        if os.path.dirname(a.image) or not os.path.exists(os.path.join(INPUT_DIR, a.image)):
            import shutil
            os.makedirs(INPUT_DIR, exist_ok=True)
            image_name = os.path.basename(a.image)
            shutil.copyfile(a.image, os.path.join(INPUT_DIR, image_name))
        else:
            image_name = a.image

    base_seed = a.seed or (int(uuid.uuid4().int) % 2_000_000_000)
    for i in range(a.count):
        seed = base_seed + i
        if image_name:
            graph, save_id = flux_dev_i2i(a.prompt, a.neg, seed, a.steps, a.width, a.height,
                                          image_name, a.denoise)
        else:
            graph, save_id = MODELS[a.model](a.prompt, a.neg, seed, a.steps, a.width, a.height)
        pid = queue(graph)
        print(f"[{i+1}/{a.count}] queued {a.model} seed={seed} {a.width}x{a.height} steps={a.steps}")
        for im in wait(pid):
            name = im["filename"]
            sub = im.get("subfolder", "")
            # SaveImage writes into output/<subfolder>/; sidecar sits beside the png
            png_rel = os.path.join(sub, name)
            sidecar = os.path.join(OUTPUT_DIR, png_rel + ".json")
            os.makedirs(os.path.dirname(sidecar), exist_ok=True)
            meta = {"prompt": a.prompt, "model": a.model, "seed": seed,
                    "steps": a.steps, "size": f"{a.width}x{a.height}", "negative": a.neg}
            if image_name:
                meta.update({"source_image": image_name, "denoise": a.denoise, "mode": "img2img"})
            with open(sidecar, "w") as f:
                json.dump(meta, f, indent=2)
            print("   ->", png_rel)

if __name__ == "__main__":
    main()
