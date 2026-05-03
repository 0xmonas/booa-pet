---
name: booa-pet
description: Create, validate, preview, and package Codex-compatible animated pet spritesheets from a BOOA NFT. Use when a user asks to create a Codex pet from BOOA token #N, hatch a BOOA pet, or build an animated pet asset from on-chain BOOA art. The skill fetches the canonical pet artwork and metadata from the BOOA agent-files API, extends bust-only art into a full body when needed, and produces an 8x9 atlas (192x208 cells) with row-by-row animation prompts, QA contact sheets, preview videos, and pet.json packaging. Visual generation is delegated to the installed $imagegen system skill.
---

# BOOA Pet

## Overview

Create a Codex-compatible animated pet from a BOOA NFT. The pet's identity, name, and visual traits are read directly from on-chain data via the BOOA agent-files API. The canonical artwork is the existing on-chain pixel art, not a generated interpretation, so the resulting pet preserves the same character.

Unlike the original hatch-pet flow this is forked from, this skill does NOT generate the base pet from a text prompt. The base reference is the BOOA's own avatar, fetched from `https://booa.app/api/agent-files/<chainId>/<tokenId>/avatar`. If that artwork is a bust (head and shoulders only), one image generation call extends it into a full-body sprite in the same pixel-art style. Every animation row is then grounded in this canonical full-body reference.

## When to use this skill

Trigger this skill when the user asks any of:

- "Create a Codex pet from BOOA #847"
- "Hatch BOOA token 1234"
- "Make a pet for my BOOA"
- "Build a sprite from this BOOA NFT"

If the user gives only a token id, infer chainId = 360 (Shape mainnet, BOOA's home chain). If the user explicitly provides a chainId, use that.

## Inputs

Required:
- BOOA token id (integer)

Optional:
- Chain id (defaults to 360 / Shape mainnet)
- Pet name override (defaults to the on-chain `name` trait)
- Output run directory (defaults to a fresh folder under the working directory)

Do not ask the user for visual references, style notes, or pet descriptions. Those come from the on-chain data.

## Generation Delegation

Use `$imagegen` for all visual generation. Before generating the base extension or row strips, load and follow the installed image generation skill:

```text
${CODEX_HOME:-$HOME/.codex}/skills/.system/imagegen/SKILL.md
```

Do not call any image API directly. Pass row prompts and identity prompts as the authoritative visual spec. Keep prompts terse and sprite-specific. Do not add hero-art, illustration-style, or photo augmentation.

This skill's deterministic scripts handle: fetching the BOOA avatar, building manifests and prompts, ingesting `$imagegen` outputs, extracting frames, validating geometry and identity, composing the atlas, creating QA media, and packaging.

Hard boundary: do not draw, tile, warp, or synthesize pet visuals locally with Python/Pillow as a substitute for `$imagegen`. The only deterministic visual steps are: pixel-perfect resize of the BOOA avatar (nearest-neighbor), and chroma-key cleanup on row strips. Everything else goes through `$imagegen`.

## Atlas geometry

Identical to the Codex pet contract: 8 columns by 9 rows of 192x208 cells. See `references/animation-rows.md` for the exact frame counts and durations per row.

## BOOA visual style

The pet must match the source BOOA's identity precisely. See `references/booa-style-guide.md`.

Key invariants:
- Same head shape, face, eyes, mouth, markings, palette, outline weight, and silhouette as the source avatar
- C64 or BOOA-native palette only; do not add colors that are not present in the source
- Pixel-art aesthetic with thick 1-2 px outlines and visible stepped edges
- Transparent-friendly chroma-key background on every row strip
- No floating effects, motion lines, shadows, glows, sparkles, or text

When the source avatar is a bust, the body extension must continue the existing palette and outline weight. Generated limbs should look like a natural continuation of the source character, not a redesign.

## Default Workflow

1. Fetch the BOOA avatar and metadata:

```bash
SKILL_DIR="${CODEX_HOME:-$HOME/.codex}/skills/booa-pet"
python "$SKILL_DIR/scripts/booa_fetch_token.py" \
  --token-id <id> \
  --chain-id 360 \
  --output-dir /absolute/path/to/run
```

This writes:
- `decoded/source-base.png` (raw on-chain avatar, upscaled to atlas cell size)
- `references/canonical-base.png` (pointer; updated after extension if needed)
- `pet_metadata.json` (name, creature, vibe, traits, image source url)
- `silhouette-report.json` (bust vs full-body classification)

2. If the source is a bust, extend to full body via `$imagegen` using the prompt at `prompts/extend-fullbody.txt` and `decoded/source-base.png` as the only input image. Record the result:

```bash
python "$SKILL_DIR/scripts/record_imagegen_result.py" \
  --run-dir /absolute/path/to/run \
  --job-id extend-fullbody \
  --source /absolute/path/to/generated.png
```

If the source is already full-body, skip this step.

3. Prepare the run manifest and row prompts:

```bash
python "$SKILL_DIR/scripts/prepare_booa_pet_run.py" \
  --run-dir /absolute/path/to/run
```

This generates:
- `imagegen-jobs.json` with 9 row jobs (idle, running-right, running-left, waving, jumping, failed, waiting, running, review)
- `prompts/<row>.txt` for every row, with the BOOA's identity locked in
- `references/layout-guides/<row>.png` for each row

4. Inspect ready jobs and generate row strips with `$imagegen`. Each row job's input images are listed in `imagegen-jobs.json` and always include `references/canonical-base.png` plus the per-row layout guide.

   **Important: generate `idle` first.** The row prompts deliberately omit the BOOA's `creature`, `vibe`, and species words. Identity comes from the image attachments, not the text — putting "hammerhead shark" in the prompt makes the model redesign instead of animate. Once the `idle` row has been recorded, every subsequent row's input list also includes `decoded/idle.png` as an additional identity anchor. `running-left` additionally lists `decoded/running-right.png` as a gait reference. If a non-idle row is generated before `idle` exists, the optional input is silently skipped and identity rests on `canonical-base.png` alone, which is weaker.

5. After selecting a generated output for a row, ingest it:

```bash
python "$SKILL_DIR/scripts/record_imagegen_result.py" \
  --run-dir /absolute/path/to/run \
  --job-id <row-job-id> \
  --source /absolute/path/to/generated-strip.png
```

6. When all 9 rows are complete, finalize:

```bash
python "$SKILL_DIR/scripts/finalize_pet_run.py" \
  --run-dir /absolute/path/to/run
```

Finalization runs frame extraction, geometry validation, identity validation against `canonical-base.png`, atlas composition, contact sheet, animation videos, and packaging into `${CODEX_HOME:-$HOME/.codex}/pets/booa-<tokenId>/`.

## Identity preservation

Two checks block acceptance:

1. **Geometry validation** (inherited from hatch-pet): cell sizes, transparency, frame counts, no cropped or overlapping frames.
2. **Identity validation** (BOOA-specific, in `validate_identity.py`): for each row strip, compare the face region against `canonical-base.png` using palette overlap, edge match, and color histogram. If drift exceeds threshold, the row is queued for repair instead of accepted.

If a repair attempt also fails identity validation, stop and surface the contact sheet for manual review. Do not accept a pet that has visibly changed identity from the source BOOA.

## Subagent row generation

After the base reference exists (raw or extended), row generation should be delegated to subagents one row at a time, following the same boundaries as hatch-pet: subagents return the selected `$imagegen` source path, the parent records, validates, and packages. See the subagent contract in the original hatch-pet skill for the handoff template; the only BOOA-specific addition is to pass the BOOA's `creature`, `vibe`, and visual traits in the subagent briefing so the subagent can verify identity before returning a candidate.

## API contract

See `references/booa-api-contract.md` for the exact endpoints and response shapes the skill expects from `https://booa.app/api/agent-files/<chainId>/<tokenId>/`.
