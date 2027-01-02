# Tech Job Market Sentiment

An analysis of how discussions in two computer-science career subreddits (`r/cscareerquestions` and `r/csMajors`) talk about the job market across ten quarter-opening snapshots from `2024Q1` to `2026Q2`.

**Live site:** [tech-job-sentiment.aniketshinde.dev](https://tech-job-sentiment.aniketshinde.dev)

## Attribution

- **Original course project (group work):** Completed by **Aniket Shinde** and **Austine Itua** for **INFO57086: Social Media Data Mining & Analysis Evaluation** (proposal, data collection, preprocessing, sentiment/topic modeling, submitted notebook, report, and slides). See [`course-brief.md`](course-brief.md), [`CS_Job_Market_Sentiment_Report.pdf`](CS_Job_Market_Sentiment_Report.pdf), [`CS_Job_Sentiment_Slides.pdf`](CS_Job_Sentiment_Slides.pdf), and [`scripts/project_Shinde_Itua.ipynb`](scripts/project_Shinde_Itua.ipynb).
- **Later continuation (individual work, not submitted):** Built afterwards by **Aniket Shinde** without modifying any submitted coursework file:
  - [`exhibit/`](exhibit/) — aggregate-only sentiment and topic exhibit (source for the numbers and screenshot below)
  - [`sampling_diagnostic/`](sampling_diagnostic/) — synthetic-data diagnostic on time-stratified sampling and coverage
  - [`sampling-exhibit/`](sampling-exhibit/) — standalone page combining the team pipeline summary, checks, and synthetic sampling diagnostic

## Workflow

```mermaid
flowchart LR
    A["1. Collect<br/>Arctic Shift API<br/>200 posts/sub/quarter<br/>+ up to 20 top-level comments"] --> B["2. Clean<br/>19,165 raw &rarr; 16,523 kept<br/>(bots, deleted, dupes, non-EN, empty)"]
    B --> C["3. Score Tone<br/>RoBERTa vs VADER<br/>(evaluated on 120 hand labels)"]
    B --> D["4. Extract Themes<br/>TF-IDF + NMF (6 topics)<br/>15,269 items (&ge;5 words)"]
    C --> E["5. Aggregate Snapshots<br/>2024Q1&ndash;2026Q2 by subreddit"]
    D --> E
    E --> F["Individual Continuation<br/>exhibit/ &amp; synthetic<br/>sampling_diagnostic/"]
```

### Pipeline Stages

1. **Collection ([`scripts/collect_reddit_data.py`](scripts/collect_reddit_data.py), notebooks):** Queried the Arctic Shift API (`sort=asc`) for the first 200 posts per subreddit per quarter (`2024Q1`–`2026Q2`) plus up to 20 top-level comments per post.
2. **Preprocessing ([`scripts/preprocessing_report.txt`](scripts/preprocessing_report.txt), [`scripts/preprocess.py`](scripts/preprocess.py)):**
   - Raw items loaded (posts + comments): **19,165**
   - After bot/AutoModerator filter: **18,155** (−1,010)
   - After removed/deleted/empty filter: **17,375** (−780)
   - After ID-based deduplication: **17,375** (−0)
   - After exact-text deduplication: **16,931** (−444)
   - After English language filter: **16,636** (−295)
   - After empty-token filter: **16,523** (−113)
3. **Sentiment Scoring ([`scripts/sentiment.py`](scripts/sentiment.py)):** Compared pretrained `cardiffnlp/twitter-roberta-base-sentiment-latest` (not fine-tuned here) against a VADER lexicon baseline (`±0.05` compound cutoff).
4. **Topic Modeling:** Applied TF-IDF + NMF (6 components) to items with 5 or more words (**15,269** of 16,523 items). Topic labels were assigned by hand from top words.
5. **Reconciliation note (`16,523` vs `16,509`):** The submitted notebook reads merged CSVs (`19,165` raw → `16,523` cleaned). Running [`scripts/preprocess.py`](scripts/preprocess.py) as committed reads per-window JSON files (`19,149` raw → `16,509` cleaned). Of the cleaned sets, 16,508 items are shared (0 text differences, 1 RoBERTa label difference), 15 appear only in the submitted run, and 1 only in the earlier run. Why the raw inputs differ was not recorded.

## Aggregate Results

Source: committed aggregate data in [`exhibit/data.json`](exhibit/data.json) (no raw posts, usernames, or item IDs).

### Corpus Overview

- **16,523** cleaned items (**3,802** posts, **12,721** top-level comments) across `r/cscareerquestions` and `r/csMajors`.
- **Snapshot window span:** `1.1` to `4.1` days at the opening of each quarter (200 posts per subreddit per window).

### Full-Corpus Predicted Label Distribution (Unverified)

| Model | Negative | Neutral | Positive | Total |
|---|---:|---:|---:|---:|
| RoBERTa (`twitter-roberta-base-sentiment-latest`) | 4,861 (29.4%) | 9,018 (54.6%) | 2,644 (16.0%) | 16,523 |
| VADER (`±0.05` compound cutoff) | 3,597 (21.8%) | 4,077 (24.7%) | 8,849 (53.6%) | 16,523 |

### Evaluation on 120 Hand-Labeled Items

12 items per quarter (`38` `csMajors` comments, `22` `csMajors` posts, `43` `cscareerquestions` comments, `17` `cscareerquestions` posts).

| Model | Macro-F1 | Correct | Negative F1 (n=35) | Neutral F1 (n=67) | Positive F1 (n=18) |
|---|---:|---:|---:|---:|---:|
| RoBERTa | **0.737** | 93 / 120 | 0.78 | 0.82 | 0.61 |
| VADER | **0.416** | 48 / 120 | 0.57 | 0.34 | 0.34 |

### Topics (NMF, n = 15,269 items with ≥5 words)

1. General discussion / venting
2. Interview process & prep
3. Choosing a CS degree/major
4. Job market conditions & layoffs
5. Internship search & scarcity
6. AI / tech engineering roles

### Aggregate Exhibit Preview

Committed aggregate-only exhibit screenshot (`exhibit/screenshot.png`; no usernames, IDs, or post text):

![Aggregate sentiment and topic exhibit screenshot for r/cscareerquestions and r/csMajors, 2024Q1 to 2026Q2](exhibit/screenshot.png)

## Limitations

- **Opening-days snapshots, not quarterly averages:** Each "quarter" contains only the first 200 posts per subreddit (`1.1` to `4.1` days) plus up to 20 top-level comments each. These observations describe only the collected snapshots from those two communities and do not represent the broader labor market or establish causal effects.
- **Evaluation limits:** The same 120 hand-labeled items were used to compare and select between models, so the reported scores are not an independent test. Labeling procedures, blinding, and inter-annotator agreement were not recorded, and the positive class has only 18 labeled examples.
- **Topic quality:** Topic names were assigned manually from top TF-IDF/NMF words, topic coherence/quality was not formally measured, and the first topic functions as a catch-all.
- **Synthetic sampling continuation:** Results in [`sampling_diagnostic/`](sampling_diagnostic/) and [`sampling-exhibit/`](sampling-exhibit/) use invented records only; stratified sampling was not run on the Reddit collection.

## Repository Structure

```text
PROJECT.md                       Project notes, run/check commands, and decisions
course-brief.md                  INFO57086 course brief
proposal_shinde_itua.pdf         Submitted group proposal
CS_Job_Market_Sentiment_Report.pdf  Submitted group report
CS_Job_Sentiment_Slides.pdf      Submitted group slides
project_Shinde_Itua.{docx,pptx}  Submitted group source documents
scripts/                         Collection, preprocessing, scoring, submitted notebook, check.py
exhibit/                         Individual continuation: aggregate sentiment/topic exhibit
sampling_diagnostic/             Individual continuation: synthetic stratified sampling diagnostic
sampling-exhibit/                Individual continuation: standalone exhibit + synthetic diagnostic
requirements.txt                 Python dependencies for the scripts/notebooks
vercel.json                      Vercel config (git.deploymentEnabled = false)
```

## Privacy & Data Handling

Raw scraped Reddit posts, comments, and item-level derived files are intentionally excluded from Git (see `.gitignore` and [`PROJECT.md`](PROJECT.md)) following the project's ethics section. Only aggregate outputs, code, submitted coursework, and synthetic diagnostic artifacts are committed.

## Run & Check

```bash
python scripts/check.py
```

`scripts/check.py` syntax-checks `scripts/` and `exhibit/`, runs unit tests for `exhibit/`, `sampling_diagnostic/`, and `sampling-exhibit/`, and opens both `exhibit/index.html` and `sampling-exhibit/index.html` in a headless browser. Four parity tests in `exhibit/` compare against local non-committed records and are skipped unless `EXHIBIT_SOURCE` points to a checkout containing them.

Publishing is manual (`vercel --prod` when requested by the owner); pushing to Git does not trigger deployment (`git.deploymentEnabled: false` in [`vercel.json`](vercel.json)).
