# BOOA agent-files API contract

The skill reads canonical pet artwork and metadata from the public
`booa.app` agent-files endpoint. All responses are unauthenticated and
cached at the edge for ~24 hours.

## Base URL

```
https://booa.app/api/agent-files/<chainId>/<tokenId>/<file>
```

`chainId` is the EVM chain id where the BOOA NFT lives. For BOOA mainnet
(Shape Network) the chain id is `360`.

## Files used by this skill

### `avatar.svg`

```
GET https://booa.app/api/agent-files/360/<tokenId>/avatar.svg
```

Returns the canonical pixel-art SVG for the token. Render at
nearest-neighbor for crisp pixel edges. The SVG may depict either a
bust (head and shoulders) or a full body; the skill handles both
through `booa_fetch_token.py` and the optional body-extension step.

### `agent.json`

```
GET https://booa.app/api/agent-files/360/<tokenId>/agent.json
```

Returns the on-chain identity payload as JSON. The fields the skill
reads are:

- `name`            — display name, used as pet name unless the user overrides
- `description`     — long-form description
- `creature`        — short creature concept used in row prompts
- `vibe`            — speech/tone, used to flavor the pet personality
- `emoji`           — single-glyph identifier, used in the package folder name
- `skills[]`        — multi-value, informational
- `domains[]`       — multi-value, informational
- `personality[]`   — multi-value, informational
- `boundaries[]`    — multi-value, informational
- `attributes[]`    — full attribute list with `trait_type` and `value`,
                      including visual traits (Hair, Eyes, Mouth, Outfit,
                      Skin, Eyewear, Headwear, Facial Feature, Meme Core,
                      Trait Intensity, Palette). The skill picks these
                      from `attributes[]` and injects them into row
                      prompts to lock identity.

### Optional files (not used by this skill in the default flow)

- `soul.md` — narrative voice, useful for behavioral pet variations
- `identity.md` — long-form identity card
- `erc8004.json` — ERC-8004 registration record
- The bare path (no file segment) returns a ZIP of the above

## Conventions

- All trait values are UTF-8 strings, including visual descriptors.
- Visual traits are present-or-absent: a token without `Eyewear` simply
  lacks that attribute entry. The skill must treat absence as "no
  eyewear" rather than "unknown eyewear".
- Attribute order is the on-chain order; the skill must not assume
  alphabetical or grouped ordering.
- Token ids that do not exist or are not yet minted return HTTP 404.
- The endpoint is rate-limited; the skill should fetch each file at
  most once per run.
