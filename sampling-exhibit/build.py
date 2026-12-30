"""Build index.html: the project exhibit (offline, stdlib).

    python sampling-exhibit/build.py [--out DIR]

Reads no collected data: only the committed cleaning counts and the synthetic experiment in
../sampling_diagnostic. The per-seed estimates are re-run with the diagnostic's own functions,
and the build stops if they disagree with the saved report.html.
"""

import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, os.pardir, "sampling_diagnostic")
sys.path.insert(0, SOURCE)
sys.dont_write_bytecode = True

import report as r  # noqa: E402
import sampling as s  # noqa: E402

LO, HI, BUCKET = 20.0, 65.0, 0.5  # axis of the seed plot, percent
CLEANING = os.path.join(HERE, os.pardir, "scripts", "preprocessing_report.txt")
# Recorded in exhibit/data.json at commit 4ee8e0a; test_build.py compares when that commit exists.
MODELS = (("RoBERTa", "cardiffnlp/twitter-roberta-base-sentiment-latest", 0.737, 93),
          ("VADER", "word-list baseline", 0.416, 48))
LABELED = 120


def experiment(percent):
    """The saved scenario, plus every seed's weighted estimate."""
    d = r.scenario(percent)
    frame, _ = s.prepare(r.dirty(r.synthetic(percent)), r.START, r.END)
    edges = s.bin_edges(r.START, r.END, r.N_BINS)
    d["seeds"] = [s.weighted_share(frame, s.stratified_sample(frame, edges, r.K, seed), edges, "marker")
                  for seed in range(r.SWEEP)]
    return d


def check_against_saved(drift, flat):
    with open(os.path.join(SOURCE, "report.html"), encoding="utf-8") as f:
        saved = f.read()
    for d in (drift, flat):
        row = "".join(f"<td>{v}</td>" for v in (
            r.pct(d["truth"]), r.pct(d["opening"]["estimate"]), r.pct(d["stratified"]["estimate"]),
            r.pct(d["stratified"]["unweighted"]),
            f"{r.pct(min(d['seeds']))} to {r.pct(max(d['seeds']))}"))
        if row not in saved:
            raise SystemExit("re-run disagrees with sampling_diagnostic/report.html")


def at(share):
    """Position on the seed axis, as a CSS percentage."""
    x = 100 * (100 * share - LO) / (HI - LO)
    if not 0 <= x <= 100:
        raise ValueError(f"{share} is off the axis")
    return f"{x:.2f}%"


def cells(rule, row):
    out = []
    for b in row["bins"]:
        n, got = b["available"], b["selected"]
        kind = "none" if not n else "hit " + rule if got else "miss"
        label = "&ndash;" if not n else got
        out.append(f'<div class="cell {kind}" title="Bin {b["bin"] + 1}: {got} of {n} selected">{label}</div>')
    return "".join(out)


def truth_bars(d):
    out = []
    for i, v in enumerate(d["bin_truth"]):
        if v is None:
            out.append(f'<div class="col" title="Bin {i + 1}: no records"><em>none</em></div>')
        else:
            out.append(f'<div class="col" title="Bin {i + 1}: {r.pct(v)} known share">'
                       f'<em>{100 * v:.0f}%</em><i style="height:{1.9 * 100 * v:.0f}px"></i></div>')
    return "".join(out)


def seed_plot(name, d, verdict):
    stacks = collections.Counter()
    dots = []
    for v in sorted(d["seeds"]):
        key = int(100 * v / BUCKET)
        dots.append(f'<b style="left:{at((key + 0.5) * BUCKET / 100)};bottom:{stacks[key] * 4}px"></b>')
        stacks[key] += 1
    if max(stacks.values()) * 4 > 92:
        raise ValueError("seed stack is taller than the plot")
    truth, first, seed0 = d["truth"], d["opening"]["estimate"], d["stratified"]["estimate"]
    closer = sum(abs(v - truth) < abs(first - truth) for v in d["seeds"])
    return f"""<div class="run">
<h3>{name}</h3><p>{verdict.format(closer=closer, n=len(d["seeds"]))}</p>
<div class="plot" role="img" aria-label="{name}: known share {r.pct(truth)}, first 200 {r.pct(first)},
stratified over {len(d["seeds"])} seeds {r.pct(min(d["seeds"]))} to {r.pct(max(d["seeds"]))}">
{"".join(dots)}
<span class="truth" style="left:{at(truth)}"></span>
<span class="first" style="left:{at(first)}"></span>
</div>
<dl><div><dt><i class="k t"></i>Known</dt><dd>{r.pct(truth)}</dd></div>
<div><dt><i class="k a"></i>First 200</dt><dd>{r.pct(first)}</dd></div>
<div><dt><i class="k b"></i>Stratified, {len(d["seeds"])} seeds</dt><dd>{r.pct(min(d["seeds"]))} to {r.pct(max(d["seeds"]))}</dd></div>
<div><dt>Seed 0 alone</dt><dd>{r.pct(seed0)}</dd></div></dl></div>"""


def project():
    """The team project: question, pipeline and the two checks on it."""
    with open(CLEANING, encoding="utf-8") as f:
        counts = dict(re.findall(r"^(.+?): (\d+)", f.read(), re.M))
    raw = int(counts["Raw items loaded (posts + comments)"])
    left = [("Collected", raw)] + [(label, int(counts[key])) for label, key in (
        ("Bots removed", "After bot/AutoModerator filter"),
        ("Deleted or empty removed", "After removed/deleted/empty content filter"),
        ("Repeated text removed", "After exact-text dedup"),
        ("Non-English removed", "After language filter (English only)"),
        ("No usable words removed", "After empty-token filter"))]
    funnel = "".join(f'<li><span>{label}</span><s><i style="width:{100 * n / raw:.1f}%"></i></s>'
                     f'<b>{n:,}</b></li>' for label, n in left)
    models = "".join(f'<li><span><strong>{name}</strong><br>{what}</span>'
                     f'<s><i style="width:{100 * f1:.1f}%"></i></s><b>{f1:.3f}</b>'
                     f'<small>{right} of {LABELED} correct</small></li>'
                     for name, what, f1, right in MODELS)
    stages = "".join(f"<li><h3>{h}</h3><p>{p}</p></li>" for h, p in (
        ("Collect", f"r/cscareerquestions and r/csMajors, 10 quarters from 2024 to mid-2026. First {r.K} "
                    "posts per subreddit per quarter, up to 20 top-level comments each, via Arctic Shift."),
        ("Clean", f"Remove bots, deleted, repeated and non-English items: {raw:,} down to {left[-1][1]:,}."),
        ("Score tone", "Label each item negative, neutral or positive with a pretrained transformer, "
                       "compared against a simple word list."),
        ("Find themes", "Group longer items into 6 themes (TF-IDF and NMF), named by hand from their top words."),
        ("Compare quarters", "Set tone and themes side by side over time. Each point is an opening-days "
                             "snapshot, not a quarterly average.")))
    return f"""<header><p class="by">Team course project by Aniket Shinde and Austine Itua, with a later individual continuation by Aniket Shinde</p>
<h1>How do computer science students talk about the job market, and does that change over time?</h1>
<p class="lead">The team set out to study tone and themes on two Reddit career communities and to read them
against reported tech layoffs. This page shows how the study works and how far its evidence reaches.
It reports no tone, theme or layoff findings.</p></header>
<section class="band"><h2>The team pipeline</h2><ol class="stages">{stages}</ol></section>
<section class="band checks">
<div><h2>What cleaning kept</h2><ul class="bars funnel">{funnel}</ul>
<p class="note">From the submitted run. An earlier script run on slightly different raw files kept 16,509;
why the inputs differed was not recorded.</p></div>
<div><h2>Which tone model agreed with hand labels</h2><ul class="bars models">{models}</ul>
<p class="note">Macro-F1 on {LABELED} hand-labeled items (1.0 is perfect). The same items were used to pick the
model, and the labeling procedure was not recorded, so this is not an independent test.</p></div></section>
"""


def render(drift, flat):
    first, strat = drift["opening"]["coverage"], drift["stratified"]["coverage"]
    reach = lambda c: f"{c['populated_bins_reached']}/{c['populated_bins']}"
    ticks = "".join(f'<span style="left:{at(t / 100)}">{t}%</span>' for t in (20, 30, 40, 50, 60))
    numbers = "".join(f"<span>{i + 1}</span>" for i in range(r.N_BINS))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>CS career talk on Reddit: project exhibit</title>
<style>
:root {{ color-scheme:light; --ink:#17191c; --mute:#5c636b; --line:#dcdfe3; --a:#1f6fd0; --b:#f47230; }}
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ background:#fff; color:var(--ink); font:15px/1.45 system-ui,sans-serif;
  font-variant-numeric:tabular-nums; max-width:1240px; margin:auto; padding:22px 32px; }}
header {{ border-bottom:2px solid var(--ink); padding-bottom:16px; }}
h1 {{ max-width:34ch; margin-top:6px; font-size:32px; line-height:1.15; letter-spacing:-.015em; }}
h2 {{ font-size:16px; margin-bottom:6px; }} h3 {{ font-size:14px; }}
.by {{ font-size:13px; color:var(--mute); width:100%; }}
.lead {{ max-width:80ch; margin-top:8px; }}
.band {{ padding:18px 0; border-bottom:1px solid var(--line); }}
ol,ul {{ list-style:none; }}
.stages {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:16px; counter-reset:s; }}
.stages li {{ counter-increment:s; border-top:3px solid var(--ink); padding-top:8px; font-size:13px; }}
.stages h3::before {{ content:counter(s) ". "; }}
.checks {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:36px; }}
.bars li {{ display:grid; grid-template-columns:170px minmax(0,1fr) 52px; gap:2px 10px; align-items:center; font-size:13px; margin-bottom:5px; }}
.bars s {{ text-decoration:none; height:14px; background:#eef0f2; }}
.bars i {{ display:block; height:100%; background:#59616a; }}
.bars b {{ text-align:right; }}
.models span {{ overflow-wrap:anywhere; font-size:12px; }}
.models small {{ grid-column:2/-1; color:var(--mute); }}
.cont {{ margin-top:28px; border-top:6px solid var(--ink); padding-top:14px; }}
.big {{ font-size:28px; line-height:1.2; margin-top:12px; max-width:36ch; }}
.flag {{ display:inline-block; font-weight:600; border:1.5px solid var(--ink); padding:4px 10px; }}
main {{ display:grid; grid-template-columns:minmax(0,7fr) minmax(0,5fr); gap:36px; padding:16px 0; }}
.row {{ display:grid; grid-template-columns:104px repeat({r.N_BINS},minmax(0,1fr)); gap:3px; margin-bottom:6px; }}
.name {{ align-self:center; font-size:13px; line-height:1.25; }}
.name strong {{ display:block; font-size:30px; line-height:1.1; }}
.col {{ display:flex; flex-direction:column; justify-content:flex-end; align-items:center; height:134px; }}
.col i {{ width:100%; background:#8b929a; border-radius:3px 3px 0 0; }}
em {{ font-style:normal; font-size:11px; color:var(--mute); }}
.cell {{ height:92px; display:flex; align-items:center; justify-content:center; font-size:12px; border-radius:3px; }}
.hit.a {{ background:var(--a); color:#fff; }} .hit.b {{ background:var(--b); }}
.miss {{ border:1px dashed #aab0b7; color:var(--mute); }}
.none {{ background:repeating-linear-gradient(45deg,#eceef0 0 4px,#fff 4px 8px); color:var(--mute); }}
.num span {{ text-align:center; font-size:11px; color:var(--mute); }}
.note {{ font-size:13px; color:var(--mute); margin-top:6px; }}
.run {{ margin-bottom:10px; }} .run p {{ font-size:13px; color:var(--mute); min-height:38px; }}
.plot {{ position:relative; height:96px; border-bottom:1px solid var(--ink); margin:2px 6px 0; }}
.plot b {{ position:absolute; width:4px; height:4px; margin-left:-2px; border-radius:50%; background:var(--b); }}
.truth,.first {{ position:absolute; top:0; bottom:0; width:0; }}
.truth {{ border-left:2px solid var(--ink); }} .first {{ border-left:3px dashed var(--a); }}
.axis {{ position:relative; height:18px; margin:0 6px; font-size:11px; color:var(--mute); }}
.axis span {{ position:absolute; transform:translateX(-50%); }}
dl {{ display:flex; flex-wrap:wrap; gap:2px 16px; font-size:12px; margin-top:2px; }}
dl div {{ display:flex; gap:5px; align-items:center; }} dd {{ font-weight:700; }}
.k {{ display:inline-block; width:9px; height:9px; margin-right:4px; }}
.k.t {{ background:var(--ink); }} .k.a {{ background:var(--a); }} .k.b {{ background:var(--b); border-radius:50%; }}
footer {{ display:grid; grid-template-columns:1fr 1fr; gap:36px; border-top:1px solid var(--line); padding-top:12px; font-size:14px; }}
@media (max-width:900px) {{ body {{ padding:16px; }} main,footer {{ grid-template-columns:minmax(0,1fr); gap:20px; }}
  h1 {{ font-size:25px; }} .big {{ font-size:22px; }}
  .stages,.checks {{ grid-template-columns:minmax(0,1fr); gap:14px; }}
  .bars li {{ grid-template-columns:120px minmax(0,1fr) 48px; }} .row {{ grid-template-columns:repeat({r.N_BINS},minmax(0,1fr)); gap:2px; }}
  .cell {{ height:58px; }}
  .name {{ grid-column:1/-1; }} .name strong {{ display:inline; font-size:22px; margin-right:6px; }}
  .num .name {{ display:none; }} .col em,.cell {{ font-size:9px; }} }}
</style></head><body>
{project()}
<div class="cont"><p class="flag">Individual continuation. Synthetic data: every record below is invented.</p>
<h2 class="big">The first {r.K} records saw {first['populated_bins_reached']} of {first['populated_bins']} time bins.
Spreading the same {r.K} saw all {strat['populated_bins_reached']}.</h2>
<p class="lead">The pipeline takes the earliest posts of each quarter. If the mood moves later, say after layoff
news, that rule cannot see it. <strong>Stratified sampling</strong> splits the period into time bins and draws
from each in turn, then weights each bin by how many records it holds. Here the true answer is known, so the
two rules can be compared.</p></div>
<main>
<section><h2>One invented quarter, {r.N_BINS} bins of about a week</h2>
<div class="row"><div class="name">Known share with an arbitrary yes/no marker</div>{truth_bars(drift)}</div>
<div class="row"><div class="name"><strong>{reach(first)}</strong>First {r.K} by time</div>{cells('a', first)}</div>
<div class="row"><div class="name"><strong>{reach(strat)}</strong>Stratified {r.K}, seed 0</div>{cells('b', strat)}</div>
<div class="row num"><div class="name"></div>{numbers}</div>
<p class="note">Numbers are records selected per bin. Coverage counts nonempty bins: bin 7 has no records,
and bin 10 has only 4.</p></section>
<section><h2>How much does the seed matter?</h2>
{seed_plot("Marker drifts down", drift,
           "{closer} of {n} stratified seeds land closer to the known share than the first " + str(r.K) + " do.")}
{seed_plot("Control: marker stays flat", flat,
           "Only {closer} of {n} seeds beat the first " + str(r.K) + ". With no change over time, an early window does fine.")}
<div class="axis">{ticks}</div>
<p class="note">Each dot is one seed (weighted estimate, stacked in {BUCKET}-point steps). The spread is
selection randomness on one fixed dataset, not a confidence interval. First {r.K} has no seed.</p></section>
</main>
<footer>
<div><h2>What this does not establish</h2><p>Nothing about actual job-market sentiment, the size of any real
bias, or generalization to other data or people. The drift was invented to show the mechanism. Stratified
sampling has not been run on the Reddit collection: weighting needs per-bin totals that it does not hold.</p></div>
<div><h2>Who did what</h2><p>The collection, analysis, report and slides are the team's group work. After the
course, Aniket Shinde added the sampling diagnostic and this page, which were not submitted. No posts,
usernames or item-level records are included here.</p></div>
</footer>
</body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=HERE)
    args = parser.parse_args()
    drift, flat = experiment(r.DRIFT), experiment(r.FLAT)
    check_against_saved(drift, flat)
    with open(os.path.join(args.out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(render(drift, flat))


if __name__ == "__main__":
    main()
