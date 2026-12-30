# Project exhibit: CS career talk on Reddit

One self-contained browser page: the team's question and pipeline, two checks on that pipeline,
and an individual continuation on why stratified sampling matters. Open `index.html`.
No server, script or network is needed. See `RELEASE.md` for the frozen candidate.

The course project is group work by Aniket Shinde and Austine Itua. The sampling diagnostic and
this page are a later individual continuation by Aniket Shinde and were not submitted.

| On the page | Source |
|---|---|
| Question | team proposal, paraphrased |
| Pipeline | `scripts/` |
| Cleaning counts | `scripts/preprocessing_report.txt`, read at build time |
| Model scores, 16,509 note | saved offline study, commit `4ee8e0a` |
| Sampling results | `sampling_diagnostic/`, synthetic records only |

No posts, usernames, item-level records, or tone, theme or layoff findings are included.

    python sampling-exhibit/build.py                  # rewrites index.html
    python -m unittest discover -s sampling-exhibit -v
    node sampling-exhibit/browser_check.mjs           # Chrome; rewrites the three PNGs
