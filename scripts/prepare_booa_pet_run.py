#!/usr/bin/env python3
"""
prepare_booa_pet_run.py

Generates the row-level imagegen-jobs.json manifest and per-row prompt
files for a BOOA pet run. Unlike the upstream hatch-pet prepare script,
this expects:

  * decoded/source-base.png to already exist (written by booa_fetch_token.py)
  * references/canonical-base.png to already exist (initially the source,
    or the body-extended version once that generation has been recorded)
  * pet_metadata.json (BOOA name/creature/vibe/visual traits)

It does NOT plan a base text-to-image job. The base reference is the
on-chain BOOA art, period.

Outputs (relative to --run-dir):
  imagegen-jobs.json          row jobs only
  prompts/<row>.txt           one per row
  references/layout-guides/   one PNG per row, written by reusing the
                              upstream layout-guide generator if available
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROWS = [
    {"id": "idle",          "frames": 6, "describe": "neutral idle, breathing, blinking"},
    {"id": "running-right", "frames": 8, "describe": "rightward run cycle, alternating limbs"},
    {"id": "running-left",  "frames": 8, "describe": "leftward run cycle (may be mirrored from running-right if symmetric)"},
    {"id": "waving",        "frames": 4, "describe": "raise arm, wave, return"},
    {"id": "jumping",       "frames": 5, "describe": "anticipation crouch, lift, peak, descent, settle"},
    {"id": "failed",        "frames": 8, "describe": "deflated reaction, optional attached tear or smoke puff"},
    {"id": "waiting",       "frames": 6, "describe": "patient idle variant, glance or small bounce"},
    {"id": "running",       "frames": 6, "describe": "front-facing or in-place run loop"},
    {"id": "review",        "frames": 6, "describe": "focused inspection, lean or head tilt"},
]


def load_metadata(run_dir: Path) -> dict:
    p = run_dir / "pet_metadata.json"
    if not p.exists():
        raise SystemExit(f"Missing {p}. Run booa_fetch_token.py first.")
    return json.loads(p.read_text())


def build_row_prompt(row: dict, md: dict) -> str:
    name = md.get("name") or f"BOOA #{md.get('token_id')}"
    creature = md.get("creature") or "a digital pet"
    vibe = md.get("vibe") or ""
    traits = md.get("visual_traits") or {}

    def t(key: str) -> str:
        vals = traits.get(key) or []
        return vals[0] if vals else ""

    palette = t("Palette") or "C64"
    parts = [
        f"Generate a horizontal strip of {row['frames']} animation frames.",
        f"Subject: {name} — {creature}.",
        f"Vibe: {vibe}." if vibe else "",
        f"Animation: {row['describe']}.",
        "",
        "Identity is locked to the canonical base image. Do NOT redesign the "
        "face, head, eyes, mouth, markings, palette, outline weight, or "
        "silhouette. Only pose changes.",
        f"Palette: {palette}. Use only colors present in the canonical base, "
        "plus the chroma-key background.",
        "Pixel-art aesthetic. 1-2 px outlines. Hard stepped edges. No "
        "antialiasing, no soft shadows, no motion lines, no floating effects.",
        "Background: flat chroma-key, no scenery, no text, no UI, no borders.",
        f"Frames: {row['frames']} cells in one row. Each frame fits in a "
        "192x208 box with safe padding. Pet must not cross frame boundaries.",
        "Use the attached layout guide image for frame count, slot spacing, "
        "centering, and safe padding only — guide marks must not be visible "
        "in the output.",
    ]
    return "\n".join(p for p in parts if p)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    run_dir: Path = args.run_dir.resolve()
    md = load_metadata(run_dir)
    prompts_dir = run_dir / "prompts"
    prompts_dir.mkdir(exist_ok=True)
    refs_dir = run_dir / "references"
    refs_dir.mkdir(exist_ok=True)

    canonical = refs_dir / "canonical-base.png"
    if not canonical.exists():
        raise SystemExit(
            f"Missing {canonical}. Run booa_fetch_token.py and (if bust) the "
            "extend-fullbody $imagegen step first."
        )

    layout_guide_dir = refs_dir / "layout-guides"
    layout_guide_dir.mkdir(exist_ok=True)

    jobs = []
    for row in ROWS:
        prompt_path = prompts_dir / f"{row['id']}.txt"
        prompt_path.write_text(build_row_prompt(row, md) + "\n")

        guide_path = layout_guide_dir / f"{row['id']}.png"
        # Layout guide is optional at this stage; the agent may run the
        # upstream generate-layout-guides logic later. We list the path
        # so the manifest is forward-compatible.

        job = {
            "id": row["id"],
            "kind": "row-strip",
            "frames": row["frames"],
            "prompt_file": str(prompt_path.relative_to(run_dir)),
            "input_images": [
                {"path": "references/canonical-base.png", "role": "canonical pet identity"},
                {"path": str(guide_path.relative_to(run_dir)), "role": "layout guide", "optional": True},
            ],
            "output_path": f"decoded/{row['id']}.png",
            "status": "pending",
        }
        jobs.append(job)

    manifest = {
        "kind": "booa-pet",
        "version": 1,
        "token_id": md.get("token_id"),
        "chain_id": md.get("chain_id"),
        "pet_name": md.get("name"),
        "atlas": {"cols": 8, "rows": 9, "cell_w": 192, "cell_h": 208},
        "jobs": jobs,
    }

    (run_dir / "imagegen-jobs.json").write_text(json.dumps(manifest, indent=2))
    print(f"Wrote {len(jobs)} row jobs and prompts to {run_dir}")
    print("Next: run $imagegen for each row job (see imagegen-jobs.json), then record results.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
