# Release candidate: CS career talk project exhibit

Frozen 2026-12-30. Local candidate only: not deployed, not pushed.

## Candidate
`index.html` is the whole browser artifact: one static file, no script, server or network.
`desktop.png` (1440px, full page), `mobile.png` (390px, full page) and `preview.png`
(1440x900, first screen) are Chrome captures of it.

## SHA-256
```
01f8fa7f718d0eb9af1bed2f120ccbd6a562eb23134232eb307b9c646652fb28 *index.html
1638a9d5a31a1dfd3f3130d115f6ff774073351eaf4ab45e49c8582a045ca12d *desktop.png
9b8b82c2ce85241f5520b8eb6c1faa1b67951d5635980e2290a7f7c744f8859c *mobile.png
6396e1960a8ce4ca5c6386f6459e30cada9dcbdbc34be6cf108aaa04cea5c787 *preview.png
```
Check with `sha256sum index.html desktop.png mobile.png preview.png`. Rerunning
`browser_check.mjs` rewrites the PNGs, and another Chrome version may change their hashes.

## Checks run on this candidate
- `python -m unittest discover -s sampling-exhibit`: 2 passed
- `python -m unittest discover -s sampling_diagnostic`: 12 passed
- `node sampling-exhibit/browser_check.mjs`: passed at 1440px and 390px; no overflow or
  clipped text, no console errors, local requests only

## Contents and limits
- Real: pipeline description, cleaning counts, model agreement on 120 labeled items. The same
  items chose the model and the labeling procedure is not recorded.
- Synthetic: all sampling results. They say nothing about job-market sentiment, the size of
  real bias or generalization. Stratified sampling was not run on the Reddit collection.
- Excluded: posts, usernames, item-level records, proposal file, report, slides, and tone,
  theme or layoff findings.

## Before publishing
- Austine Itua is named as co-author. Tell them before it goes public.
- The `4ee8e0a` score check is skipped in a checkout that lacks that commit.
- Publishing this folder alone works for viewing. Rebuilding and tests need the repository.
