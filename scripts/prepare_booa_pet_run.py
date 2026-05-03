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
    """
    Identity comes from the attached reference images, NOT from the prompt
    text. We deliberately do NOT mention `creature` (e.g. "hammerhead shark"),
    `vibe`, or any species/lore words in the row prompt: the model interprets
    those as a redesign brief and stops following the canonical reference.
    The only textual cues in the prompt are pose, frame count, palette, and
    style invariants. Visual identity = the image attachments.
    """
    traits = md.get("visual_traits") or {}
    palette = (traits.get("Palette") or ["C64"])[0]
    parts = [
        f"Generate a horizontal strip of {row['frames']} animation frames showing the EXACT same character that appears in the attached canonical reference image.",
        f"Pose: {row['describe']}.",
        "",
        "Identity is locked to the attached reference image(s). Do NOT redesign the character. Do NOT reinterpret the species. Do NOT add or remove visual features (eyes, mouth, markings, accessories, outfit). The only thing that changes between this row and the reference is body pose.",
        f"Palette: {palette}. Use only colors that already appear in the canonical reference image, plus the chroma-key background. Do not introduce new hues.",
        "Pixel-art aesthetic. 1-2 px hard outlines. Stepped pixel edges. No antialiasing, no soft shadows, no glow, no motion lines, no speed marks, no floating effects.",
        "Background: flat chroma-key only. No scenery, text, UI, borders, or shadows.",
        f"Frames: {row['frames']} cells in one horizontal row. Each frame fits inside a 192x208 box with safe padding. The character must not cross frame boundaries.",
        "If a layout guide image is attached, use it only for frame count, slot spacing, centering, and safe padding. Guide marks, boxes, or labels must not appear in the output.",
        "If multiple reference images are attached, treat them all as authoritative for the same single character. Match silhouette, palette, outline weight, and identity across all of them.",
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

        # Chain referencing: once `idle` has been recorded, every subsequent
        # row should also receive idle.png as an additional reference. This
        # gives the model a second authoritative "this is the character"
        # anchor in addition to canonical-base.png, which we found is the
        # difference between a faithful pose and a goblin redesign once
        # motion language enters the prompt.
        inputs = [
            {"path": "references/canonical-base.png", "role": "canonical pet identity"},
            {"path": str(guide_path.relative_to(run_dir)), "role": "layout guide", "optional": True},
        ]
        if row["id"] != "idle":
            inputs.append({
                "path": "decoded/idle.png",
                "role": "approved idle pose — match silhouette, palette, identity",
                "optional": True,
            })
        if row["id"] == "running-left":
            inputs.append({
                "path": "decoded/running-right.png",
                "role": "rightward gait reference for leftward row",
                "optional": True,
            })

        job = {
            "id": row["id"],
            "kind": "row-strip",
            "frames": row["frames"],
            "prompt_file": str(prompt_path.relative_to(run_dir)),
            "input_images": inputs,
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
