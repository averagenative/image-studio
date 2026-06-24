#!/usr/bin/env python3
"""Evaluate models on a fixed benchmark prompt set so quality is comparable across
models / quants. Outputs land in output/ tagged `eval-<model>-<case>`, so the
gallery shows them side by side. Same seed + prompts every run = honest comparison.

Usage:
  python3 eval.py                          # eval every ready model in generate.MODELS
  python3 eval.py --models flux-dev        # just one
  python3 eval.py --steps 32 --seed 777    # crank quality / change the control seed
"""
import argparse, json, os, sys
import generate as g  # reuse the same graph builders + queue/wait

# A deliberately diverse battery: face, in-image text, dense scene, nature, illustration.
BENCH = [
    ("portrait", "a close-up portrait of a weathered old fisherman, deep wrinkles, soft window light, photographic, sharp eyes"),
    ("text",     'a vintage travel poster with bold retro lettering that reads "GREETINGS FROM MARS"'),
    ("scene",    "a crowded cyberpunk night market in the rain, neon signage, reflections on wet pavement, cinematic"),
    ("nature",   "a misty pine forest at dawn, volumetric god rays, dew, ultra detailed"),
    ("style",    "a loose watercolor illustration of a sleeping fox, soft color washes, visible paper texture"),
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=list(g.MODELS))
    ap.add_argument("--seed", type=int, default=12345)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=1024)
    a = ap.parse_args()

    for model in a.models:
        if model not in g.MODELS:
            print(f"skip {model}: not registered in generate.MODELS", file=sys.stderr); continue
        builder = g.MODELS[model]
        for case, prompt in BENCH:
            graph, save_id = builder(prompt, "", a.seed, a.steps, a.width, a.height)
            graph[save_id]["inputs"]["filename_prefix"] = f"eval-{model}-{case}"
            pid = g.queue(graph)
            print(f"eval {model}/{case} seed={a.seed} steps={a.steps}")
            for im in g.wait(pid):
                rel = os.path.join(im.get("subfolder", ""), im["filename"])
                side = os.path.join(g.OUTPUT_DIR, rel + ".json")
                os.makedirs(os.path.dirname(side), exist_ok=True)
                with open(side, "w") as f:
                    json.dump({"prompt": prompt, "model": model, "seed": a.seed,
                               "steps": a.steps, "size": f"{a.width}x{a.height}",
                               "eval": case}, f, indent=2)
                print("   ->", rel)

if __name__ == "__main__":
    main()
