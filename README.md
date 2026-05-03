# booa-pet

A Codex skill that turns a BOOA NFT into an animated pet spritesheet.

The skill reads the canonical on-chain BOOA art and metadata from
`https://booa.app/api/agent-files`, extends bust-only art to a full
body when needed, and produces a Codex-compatible 8x9 atlas with
nine animation rows. The image generation calls are delegated to
the installed `$imagegen` Codex skill — `booa-pet` itself only
fetches data, builds prompts and manifests, and runs deterministic
post-processing.

This repository is forked from the openai/skills `hatch-pet` skill
(Apache 2.0). The deterministic pipeline scripts (frame extraction,
geometry validation, atlas composition, packaging, QA) are reused
with attribution preserved in `LICENSE.txt` and `NOTICE`. The
`SKILL.md`, prompts, manifests, and BOOA-specific Python scripts
under `scripts/booa_*.py` and `scripts/prepare_booa_pet_run.py` are
written for this repo.

## Install

Place the repo under your Codex skills directory:

```bash
git clone https://github.com/0xmonas/booa-pet.git \
  "${CODEX_HOME:-$HOME/.codex}/skills/booa-pet"
```

Codex auto-loads `SKILL.md` from the directory. The `$imagegen`
system skill must already be installed.

Python dependencies (only the BOOA-specific scripts need these):

```bash
pip install Pillow cairosvg
```

If `cairosvg` is unavailable, the fetch script falls back to
`svglib + reportlab`.

## Usage from Codex

Trigger the skill with any BOOA token id:

> Create a Codex pet from BOOA #847.

The skill will:

1. Fetch `avatar.svg` and `agent.json` from the BOOA agent-files API.
2. Classify the avatar as bust or full-body.
3. If bust, run one `$imagegen` call to extend to a full-body sprite,
   keeping every existing pixel of the head and shoulders unchanged.
4. Generate nine row strips through `$imagegen`, all grounded in the
   canonical full-body reference and the BOOA's on-chain traits.
5. Validate geometry and identity, repair any failing rows, compose
   the final atlas, build a contact sheet and per-state preview
   videos, and write `pet.json` plus `spritesheet.webp` to
   `${CODEX_HOME:-$HOME/.codex}/pets/booa-<tokenId>/`.

## Manual run (without Codex)

For testing the pipeline end-to-end without Codex orchestration:

```bash
SKILL_DIR=$(pwd)
RUN_DIR=/tmp/booa-pet-runs/847

python "$SKILL_DIR/scripts/booa_fetch_token.py" \
  --token-id 847 \
  --output-dir "$RUN_DIR" --force

# If silhouette-report.json says bust, run $imagegen with
# prompts/extend-fullbody.txt and decoded/source-base.png, then:
python "$SKILL_DIR/scripts/record_imagegen_result.py" \
  --run-dir "$RUN_DIR" \
  --job-id extend-fullbody \
  --source /path/to/extended.png

python "$SKILL_DIR/scripts/prepare_booa_pet_run.py" --run-dir "$RUN_DIR"

# Run $imagegen for each row, then record results, then:
python "$SKILL_DIR/scripts/finalize_pet_run.py" --run-dir "$RUN_DIR"
python "$SKILL_DIR/scripts/validate_identity.py" --run-dir "$RUN_DIR"
```

## Repository layout

```
SKILL.md                       Codex skill manifest (BOOA-specific)
LICENSE.txt                    Apache 2.0 (preserved from upstream)
NOTICE                         Attribution and modification list
README.md                      this file
agents/openai.yaml             Codex skill metadata
references/
  animation-rows.md            Atlas geometry (cells, frames, durations)
  booa-api-contract.md         Endpoints and response shapes
  booa-style-guide.md          Identity invariants and style rules
  codex-pet-contract.md        Codex pet runtime contract
  qa-rubric.md                 Manual review rubric
scripts/
  booa_fetch_token.py          BOOA-specific: fetch avatar + metadata
  prepare_booa_pet_run.py      BOOA-specific: row prompts + manifest
  validate_identity.py         BOOA-specific: identity diff vs base
  ...                          deterministic pipeline scripts
                               reused from upstream hatch-pet (Apache 2.0)
```

## License

Apache License 2.0. See `LICENSE.txt` and `NOTICE` for the upstream
attribution and the list of modifications.
