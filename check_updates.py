#!/usr/bin/env python3
"""Keep up with newer image models. Read-only: asks the Hugging Face API what's
new among GGUF image-model repos by the orgs that ship ComfyUI-ready quants, and
flags which tracked models are/aren't installed locally. Prints a report only —
adopting a model is still a deliberate step (see the footer).

Usage:  python3 check_updates.py
Pair with the scheduler/cron to run it monthly so new releases don't slip by.
"""
import glob, json, os, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(ROOT, "models")

# Models we actively track: (repo, friendly label, local file glob hint under models/)
TRACKED = [
    ("city96/FLUX.1-dev-gguf",      "FLUX.1 dev (in use)", "unet/flux1-dev"),
    ("city96/FLUX.2-dev-gguf",      "FLUX.2 dev",          "unet/flux2-dev"),
    ("unsloth/FLUX.2-klein-4B-GGUF","FLUX.2 klein 4B",     "unet/*klein*"),
    ("city96/Qwen-Image-gguf",      "Qwen-Image",          "unet/*qwen*"),
]
# Orgs that reliably publish ComfyUI-ready GGUF quants of new image models.
AUTHORS = ["city96", "unsloth", "Comfy-Org", "QuantStack"]
# Keywords that mark a repo as an image model worth noticing.
KEYWORDS = ("flux", "qwen-image", "sd3", "sana", "z-image", "lumina", "hidream",
            "chroma", "kolors", "pixart", "wan", "cosmos")

def hf(url):
    req = urllib.request.Request(url, headers={"User-Agent": "image-studio-check"})
    return json.load(urllib.request.urlopen(req, timeout=25))

def installed(hint):
    return bool(glob.glob(os.path.join(MODELS_DIR, hint + ("" if "*" in hint else "*"))))

def main():
    print("== Tracked models ==")
    for repo, label, hint in TRACKED:
        try:
            m = hf(f"https://huggingface.co/api/models/{repo}")
            lm = (m.get("lastModified") or "?")[:10]
            dl = m.get("downloads", "?")
            have = "INSTALLED" if installed(hint) else "not installed"
            print(f"  {label:22} {repo:32} updated {lm}  dl={dl}  [{have}]")
        except Exception as e:
            print(f"  {label:22} {repo:32} ERROR: {e}")

    print("\n== Recently-updated image GGUF repos (by tracked orgs) ==")
    seen = set()
    for author in AUTHORS:
        try:
            lst = hf(f"https://huggingface.co/api/models?author={author}"
                     "&sort=lastModified&direction=-1&limit=25")
        except Exception as e:
            print(f"  {author}: ERROR {e}"); continue
        shown = 0
        for m in lst:
            rid = m.get("id") or m.get("modelId") or ""
            low = rid.lower()
            if "gguf" not in low or not any(k in low for k in KEYWORDS):
                continue
            if rid in seen:
                continue
            seen.add(rid)
            lm = (m.get("lastModified") or "")[:10]
            print(f"  [{author}] {lm}  {rid}")
            shown += 1
            if shown >= 6:
                break

    print("\nAdopt one: add its files to setup.sh, write a builder in generate.py,")
    print("register it in MODELS, restart the container, then `python3 eval.py --models <name>`.")

if __name__ == "__main__":
    main()
