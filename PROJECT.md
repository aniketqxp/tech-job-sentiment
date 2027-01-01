# Tech Job Market Sentiment

A course project measuring how people on Reddit talk about the computer science job market, by Aniket Shinde and Austine Itua, plus later individual work on how the posts were sampled.

## Run and check

- Run: the notebooks in `scripts/` (packages in `requirements.txt`); open `exhibit/index.html` and `sampling-exhibit/index.html` directly.
- Check: `python scripts/check.py`. It runs the tests of the three continuation folders, checks the scripts can be read, and opens both pages. Four exhibit tests compare against the saved records, which are not in Git; they are skipped unless `EXHIBIT_SOURCE` points at a folder that has them. Work joins only if nothing here that passes today stops passing.

## Where things live

- Current version: the private repo `aniketqxp/tech-job-sentiment`. Every task starts from it and ends in it.
- Publishing: the site is on Vercel. Pushing does not publish it (`git.deploymentEnabled` in `vercel.json`). Publishing is done from the folder with `vercel --prod`, only when the owner asks.
- Old unsorted changes: branches named `leftovers/<date>` in the private repo.
- Data: The scraped Reddit posts and comments, and files made from them, stay on this computer (`data/` and the ignored files in `scripts/`). They are not shared, following the project's ethics section.

## Decisions

- 2026-12-31: The submitted report, slides and final notebook (renamed for submission) are in, together with the two exhibits and the sampling study. The continuation is individual work; the course project is group work.

## Tried, not kept

