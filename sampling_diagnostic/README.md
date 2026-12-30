# Sampling and coverage diagnostic (individual continuation)

**Attribution.** The course project is group work by Aniket Shinde and Austine Itua. This folder
is a later individual continuation by Aniket Shinde and was not submitted.

**Separate from the historical results.** It reads no collected data, changes no coursework or
exhibit file, and does not recompute or correct any earlier number. The historical samples
remain what they were: the first 200 posts per subreddit from each quarter's opening days.

All records here are invented. Python 3.10+ standard library, no network, no models.

    python sampling_diagnostic/report.py                      # rewrites report.html
    python -m unittest discover -s sampling_diagnostic -v

## Method

1. **Frame.** Keep records with a string `id` and integer `created_utc` in `[start, end)`.
   Identical repeats collapse to one; an id with disagreeing versions is dropped whole.
2. **Bins.** Equal-width, half-open time bins (13 per quarter here, about a week each).
3. **Allocation.** One slot per bin in turn until the budget is spent. A bin that runs out passes
   its share on. Turn order and picks within a bin come from a seeded SHA-256, not input order.
4. **Coverage.** Per bin: available, selected, and `empty` / `sparse` / `ok` (sparse means fewer
   records than an equal share of the budget). Overall: bins reached and time spanned.
5. **Estimate.** Equal allocation over-represents quiet bins, so shares are weighted by each
   bin's size in the frame. A budget smaller than the number of bins leaves bins unreached;
   the weighted share then describes only the reached ones.

## Limits

`LIMITS` in `sampling.py`, printed at the foot of the report. In short: coverage of the supplied
records is not coverage of what was posted, time balance is not representativeness, and a
time-stratified sample is not a leakage-safe train/test split.

This does not collect anything. Using it on real data would need a full per-window listing first,
which the historical collection does not hold.
