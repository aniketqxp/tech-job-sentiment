"""Build report.html from an invented quarter with a known answer (offline, stdlib).

    python sampling_diagnostic/report.py [--out DIR]

Every record is made up. "marker" is an arbitrary yes/no attribute, not sentiment.
"""

import argparse
import html
import os

import sampling as s

HERE = os.path.dirname(os.path.abspath(__file__))
START, END = 978307200, 986083200  # 2001-01-01 to 2001-04-01 UTC: an invented quarter
N_BINS, K, SEED, SWEEP = 13, 200, 0, 200
VOLUME = [150, 150, 140, 160, 150, 140, 0, 130, 150, 4, 160, 150, 140]
DRIFT = [60, 55, 48, 42, 38, 34, 30, 28, 25, 25, 22, 21, 20]  # marker percent per bin
FLAT = [35] * N_BINS


def synthetic(percent):
    """Exactly round(n * percent / 100) marked records per bin, spread through the bin."""
    edges = s.bin_edges(START, END, N_BINS)
    records = []
    for b, (n, p) in enumerate(zip(VOLUME, percent)):
        marked = (n * p + 50) // 100
        for j in range(n):
            records.append({
                "id": f"syn-{b:02d}-{j:03d}",
                "created_utc": edges[b] + (edges[b + 1] - edges[b]) * j // n,
                # 7919 is prime and larger than any n: scatters marks through the bin
                "marker": j * 7919 % n < marked,
            })
    return records


def dirty(records):
    """Add the faults the diagnostic has to report."""
    return records + [
        dict(records[0]), dict(records[1]),              # exact repeats
        {"id": "syn-x", "created_utc": START + 5},       # one id, two versions
        {"id": "syn-x", "created_utc": START + 6},
        {"id": "syn-late", "created_utc": END},          # end is exclusive
        {"id": "syn-bad", "created_utc": "yesterday"},
    ]


def scenario(percent):
    frame, counts = s.prepare(dirty(synthetic(percent)), START, END)
    edges = s.bin_edges(START, END, N_BINS)
    opening = s.opening_sample(frame, K)
    stratified = s.stratified_sample(frame, edges, K, SEED)
    sweep = [s.weighted_share(frame, s.stratified_sample(frame, edges, K, seed), edges, "marker")
             for seed in range(SWEEP)]
    return {
        "counts": counts,
        "truth": s.share(frame, "marker"),
        "bin_truth": [s.share(b, "marker") for b in s.split_bins(frame, edges)],
        "opening": {"estimate": s.share(opening, "marker"),
                    "coverage": s.coverage(frame, opening, edges, K // N_BINS)},
        "stratified": {"estimate": s.weighted_share(frame, stratified, edges, "marker"),
                       "unweighted": s.share(stratified, "marker"),
                       "coverage": s.coverage(frame, stratified, edges, K // N_BINS)},
        "sweep": {"seeds": SWEEP, "min": min(sweep), "mean": sum(sweep) / len(sweep),
                  "max": max(sweep)},
    }


def pct(x):
    return f"{100 * x:.1f}%"


def svg(d):
    left, width, step = 46, 720, 720 / N_BINS
    out = []

    def text(x, y, value, anchor="start", cls="m"):
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" class="{cls}">{value}</text>')

    def grid(base, height, top, ticks, suffix=""):
        for t in ticks:
            y = base - height * t / top
            out.append(f'<line x1="{left}" x2="{left + width}" y1="{y:.1f}" y2="{y:.1f}" class="g"/>')
            text(left - 6, y + 4, f"{t}{suffix}", "end")

    def bar(x, base, w, h, cls, tip):
        r = min(4, h)
        out.append(f'<path class="{cls}" d="M{x:.1f} {base}v{r - h:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}'
                   f'h{w - 2 * r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{h - r:.1f}z"><title>{tip}</title></path>')

    opening = d["opening"]["coverage"]["bins"]
    strat = d["stratified"]["coverage"]["bins"]

    text(0, 14, "Records available per bin (grey = the whole invented quarter)", cls="h")
    grid(130, 96, 200, (0, 100, 200))
    for i, b in enumerate(opening):
        x = left + i * step
        if b["available"]:
            bar(x + 8, 130, step - 16, 96 * b["available"] / 200, "n",
                f"Bin {i + 1}: {b['available']} available")
        if b["status"] != "ok":
            text(x + step / 2, 122, b["status"], "middle")

    text(0, 168, "Records selected per bin", cls="h")
    grid(300, 108, 160, (0, 80, 160))
    for i, (a, b) in enumerate(zip(opening, strat)):
        x = left + i * step
        for offset, row, cls, name in ((6, a, "a", "Opening"), (step / 2 + 1, b, "b", "Stratified")):
            if row["selected"]:
                bar(x + offset, 300, step / 2 - 7, 108 * row["selected"] / 160, cls,
                    f"{name}, bin {i + 1}: {row['selected']} selected")

    text(0, 342, "Share of records with the marker", cls="h")
    grid(540, 170, 70, (0, 20, 40, 60), "%")

    def level(v):
        return 540 - 170 * 100 * v / 70

    for key, cls, dash in (("truth", "t", ""), ("opening", "a", "8 4"), ("stratified", "b", "2 4")):
        v = d[key] if key == "truth" else d[key]["estimate"]
        out.append(f'<line x1="{left}" x2="{left + width}" y1="{level(v):.1f}" y2="{level(v):.1f}" '
                   f'class="l {cls}" stroke-dasharray="{dash}"/>')
    points = [(left + (i + 0.5) * step, level(v), i, v)
              for i, v in enumerate(d["bin_truth"]) if v is not None]
    for x, y, i, v in points:  # no line across the empty bin
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" class="t"><title>Bin {i + 1}: '
                   f'{pct(v)} of records available</title></circle>')
    for i in range(N_BINS):
        text(left + (i + 0.5) * step, 558, i + 1, "middle")
    text(left + width / 2, 576, "Time bin within the invented quarter (about one week each)", "middle")
    return ('<svg viewBox="0 0 780 584" role="img" aria-label="Opening-window and time-stratified '
            'selection compared on invented data; values are in the tables below">'
            + "".join(out) + "</svg>")


def table(head, rows):
    cells = lambda tag, row: "".join(f"<{tag}>{html.escape(str(c))}</{tag}>" for c in row)
    return (f"<table><tr>{cells('th', head)}</tr>"
            + "".join(f"<tr>{cells('td', r)}</tr>" for r in rows) + "</table>")


def render(drift, flat):
    estimates = table(
        ["Scenario (invented)", "Known share", "Opening 200", "Stratified 200, weighted",
         "Stratified, unweighted", f"Weighted over {SWEEP} seeds"],
        [[name, pct(d["truth"]), pct(d["opening"]["estimate"]), pct(d["stratified"]["estimate"]),
          pct(d["stratified"]["unweighted"]), f"{pct(d['sweep']['min'])} to {pct(d['sweep']['max'])}"]
         for name, d in (("Marker drifts down", drift), ("Marker flat (control)", flat))])
    cov = [drift["opening"]["coverage"], drift["stratified"]["coverage"]]
    overall = table(
        ["Coverage (drift scenario)", "Opening", "Stratified"],
        [[label, *(fmt(c[key]) for c in cov)] for label, key, fmt in (
            ("Selected", "selected", str),
            ("Populated bins reached", "populated_bins_reached", str),
            ("Populated bins", "populated_bins", str),
            ("Empty bins", "empty_bins", str),
            ("Sparse bins", "sparse_bins", str),
            ("Frame share in reached bins", "frame_share_in_reached_bins", pct),
            ("Window spanned, first to last", "window_span_share", pct),
            ("First selected", "first_selected", str),
            ("Last selected", "last_selected", str))])
    per_bin = table(
        ["Bin", "Starts", "Status", "Available", "Opening", "Stratified", "Marker share"],
        [[i + 1, a["start"][:10], a["status"], a["available"], a["selected"], b["selected"],
          "none" if v is None else pct(v)]
         for i, (a, b, v) in enumerate(zip(cov[0]["bins"], cov[1]["bins"], drift["bin_truth"]))])
    c = drift["counts"]
    cleaning = table(["Input handling", "Rows"], [[k.replace("_", " "), v] for k, v in c.items()])
    limits = "".join(f"<li>{html.escape(x)}</li>" for x in s.LIMITS)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sampling diagnostic (synthetic)</title>
<style>
:root {{ --bg:#fff; --fg:#191919; --mute:#666; --grid:#e4e4e4; --a:#257de0; --b:#f47230; }}
@media (prefers-color-scheme: dark) {{
:root {{ --bg:#191919; --fg:#efefef; --mute:#9c9c9c; --grid:#383838; --a:#338ced; --b:#e76624; }} }}
body {{ background:var(--bg); color:var(--fg); font:15px/1.5 system-ui,sans-serif;
  max-width:800px; margin:24px auto; padding:0 16px; }}
svg {{ width:100%; height:auto; }}
svg text {{ fill:var(--mute); font-size:12px; }} svg text.h {{ fill:var(--fg); font-size:13px; font-weight:600; }}
.g {{ stroke:var(--grid); }} path.n {{ fill:var(--mute); opacity:.55; }}
path.a {{ fill:var(--a); }} path.b {{ fill:var(--b); }} circle.t {{ fill:var(--fg); stroke:var(--bg); stroke-width:2; }}
line.l {{ stroke-width:2; }} line.t {{ stroke:var(--fg); }} line.a {{ stroke:var(--a); }} line.b {{ stroke:var(--b); }}
.key span {{ margin-right:18px; white-space:nowrap; }}
.key i {{ display:inline-block; width:18px; margin-right:6px; vertical-align:middle; border-top:3px solid; }}
.scroll {{ overflow-x:auto; }} table {{ border-collapse:collapse; margin:8px 0 24px; font-size:13px; }}
th,td {{ border-bottom:1px solid var(--grid); padding:4px 10px 4px 0; text-align:left; }}
</style></head><body>
<h1>What an opening window can miss</h1>
<p><strong>All data on this page is invented.</strong> It shows how a selection rule behaves when the
answer is known. It measures nothing about Reddit, the job market or the coursework results.
The drift was chosen for the demonstration, so the size of the gap means nothing outside it.</p>
<p class="key"><span><i style="border-color:var(--a)"></i>Opening: first {K} by time (long dashes)</span>
<span><i style="border-color:var(--b)"></i>Stratified across {N_BINS} time bins (dots)</span>
<span><i style="border-color:var(--fg)"></i>Known share: line for the quarter, points per bin</span></p>
{svg(drift)}
<h2>Estimates against the known answer</h2><div class="scroll">{estimates}</div>
<p>In the flat control the opening window does about as well: narrow time coverage biases an
estimate only when the thing measured changes with time, which the opening window alone cannot show.</p>
<p>Stratified selection is not exact either. A single draw of {K} moves by several points from seed
to seed (last column); what it removes is the systematic pull toward the opening days, not sampling
noise. The seed shown is 0, not one picked for closeness.</p>
<h2>Coverage</h2><div class="scroll">{overall}{per_bin}{cleaning}</div>
<h2>Limits</h2><ul>{limits}</ul>
</body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=HERE)
    args = parser.parse_args()
    with open(os.path.join(args.out, "report.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(render(scenario(DRIFT), scenario(FLAT)))


if __name__ == "__main__":
    main()
