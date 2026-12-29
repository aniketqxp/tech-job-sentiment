# Sentiment exhibit (individual continuation)

A private, offline page showing what was found, how, and how well. Open `index.html`.

**Attribution.** The course project (collection, notebook, report, slides) is group work by
Aniket Shinde and Austine Itua. This folder is an individual continuation by Aniket Shinde,
built afterwards, and was not submitted. No existing coursework file was changed.

## Reading the numbers

- Each "quarter" is the first 200 posts of that quarter per subreddit (1.1 to 4.1 days),
  plus up to 20 top-level comments per post. These are not quarterly averages, and they say
  nothing about the labor market as a whole. The submitted report does not state this.
- Macro-F1 on 120 hand-labeled items: RoBERTa 0.737, VADER 0.416. The labeling procedure is
  not recorded, and the same items chose the model, so this is not an independent test.

## 16,523 vs 16,509 items

| Run | Raw input | Raw rows | Cleaned |
|---|---|---|---|
| Submitted notebook (canonical here) | `all_posts.csv`, `all_comments.csv` | 19,165 | 16,523 |
| Earlier script run | per-window `data/raw/*.json` | 19,149 | 16,509 |

16,508 items are shared, 15 are only in the submitted run and 1 only in the earlier run.
All 16 trace to records present in just one raw input. Why the inputs differ was not recorded.
`scripts/preprocess.py` reads the JSON files, so running it as committed follows the 16,509
path, not the submitted one.

## Rebuild and check

The saved records are not in git. Point at a checkout that has them (no models or network):

    python exhibit/build.py --source <checkout>
    EXHIBIT_SOURCE=<checkout> python -m unittest discover -s exhibit -v
    node exhibit/browser_check.mjs      # Node 22+ and Chrome; rewrites screenshot.png

Without `EXHIBIT_SOURCE` the parity tests are skipped, not passed.
