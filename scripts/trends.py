"""Phase 2 output: aggregate per-item sentiment into quarterly trends.

Reads data/processed/sentiment.csv, computes per-window sentiment shares and
mean net-sentiment per subreddit, writes a trend table (sentiment_trends.csv),
a text summary (sentiment_summary.txt), and a trend chart (sentiment_trend.png).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PROCESSED = "data/processed"
WINDOW_ORDER = [
    "2024Q1", "2024Q2", "2024Q3", "2024Q4",
    "2025Q1", "2025Q2", "2025Q3", "2025Q4",
    "2026Q1", "2026Q2",
]


def load():
    df = pd.read_csv(f"{PROCESSED}/sentiment.csv")
    df["window"] = pd.Categorical(df["window"], categories=WINDOW_ORDER, ordered=True)
    return df


def build_trend_table(df):
    rows = []
    for (sub, win), grp in df.groupby(["subreddit", "window"], observed=True):
        n = len(grp)
        rows.append({
            "subreddit": sub,
            "window": win,
            "n_items": n,
            "pct_negative": round(100 * (grp["sentiment"] == "negative").mean(), 1),
            "pct_neutral": round(100 * (grp["sentiment"] == "neutral").mean(), 1),
            "pct_positive": round(100 * (grp["sentiment"] == "positive").mean(), 1),
            "mean_net_sentiment": round(grp["net_sentiment"].mean(), 4),
        })
    trend = pd.DataFrame(rows)
    trend["window"] = pd.Categorical(trend["window"], categories=WINDOW_ORDER, ordered=True)
    return trend.sort_values(["subreddit", "window"]).reset_index(drop=True)


def engagement_split(df):
    """Do high-engagement items skew more negative than the overall sample?"""
    out = []
    for sub, grp in df.groupby("subreddit", observed=True):
        med = grp["score"].median()
        high = grp[grp["score"] > med]
        low = grp[grp["score"] <= med]
        out.append({
            "subreddit": sub,
            "overall_pct_negative": round(100 * (grp["sentiment"] == "negative").mean(), 1),
            "high_engagement_pct_negative": round(100 * (high["sentiment"] == "negative").mean(), 1),
            "low_engagement_pct_negative": round(100 * (low["sentiment"] == "negative").mean(), 1),
            "median_score": med,
        })
    return pd.DataFrame(out)


def plot(trend):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
    colors = {"cscareerquestions": "#c1440e", "csMajors": "#1f6feb"}

    for sub, grp in trend.groupby("subreddit", observed=True):
        grp = grp.sort_values("window")
        ax1.plot(grp["window"].astype(str), grp["mean_net_sentiment"],
                 marker="o", label=f"r/{sub}", color=colors.get(sub), linewidth=2)
        ax2.plot(grp["window"].astype(str), grp["pct_negative"],
                 marker="s", label=f"r/{sub}", color=colors.get(sub), linewidth=2)

    ax1.axhline(0, color="#888", linestyle="--", linewidth=0.8)
    ax1.set_title("Mean net sentiment by quarter\n(positive prob - negative prob)")
    ax1.set_ylabel("Mean net sentiment")
    ax1.set_xlabel("Quarter")
    ax1.legend()
    ax1.tick_params(axis="x", rotation=45)
    ax1.grid(alpha=0.3)

    ax2.set_title("Share of negative posts/comments by quarter")
    ax2.set_ylabel("% negative")
    ax2.set_xlabel("Quarter")
    ax2.legend()
    ax2.tick_params(axis="x", rotation=45)
    ax2.grid(alpha=0.3)

    fig.suptitle("CS job-market sentiment on Reddit, 2024Q1-2026Q2", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(f"{PROCESSED}/sentiment_trend.png", dpi=120)
    print(f"Wrote {PROCESSED}/sentiment_trend.png")


def write_summary(df, trend, eng):
    lines = ["CS job-market sentiment — Phase 2 summary", "=" * 44, ""]
    overall = df["sentiment"].value_counts(normalize=True) * 100
    lines.append(f"Total scored items: {len(df)}")
    lines.append(f"Overall: {overall.get('negative', 0):.1f}% negative, "
                 f"{overall.get('neutral', 0):.1f}% neutral, "
                 f"{overall.get('positive', 0):.1f}% positive")
    lines.append("")

    for sub in sorted(trend["subreddit"].unique()):
        sgrp = trend[trend["subreddit"] == sub].sort_values("window")
        first, last = sgrp.iloc[0], sgrp.iloc[-1]
        lines.append(f"r/{sub}:")
        lines.append(f"  net sentiment {first['window']} = {first['mean_net_sentiment']:+.3f}  ->  "
                     f"{last['window']} = {last['mean_net_sentiment']:+.3f}  "
                     f"(delta {last['mean_net_sentiment'] - first['mean_net_sentiment']:+.3f})")
        lines.append(f"  %negative   {first['window']} = {first['pct_negative']}%  ->  "
                     f"{last['window']} = {last['pct_negative']}%")
        most_neg = sgrp.loc[sgrp["mean_net_sentiment"].idxmin()]
        lines.append(f"  most negative quarter: {most_neg['window']} "
                     f"(net {most_neg['mean_net_sentiment']:+.3f}, {most_neg['pct_negative']}% neg)")
        lines.append("")

    lines.append("Engagement analysis (high vs low score, split at median):")
    for _, r in eng.iterrows():
        lines.append(f"  r/{r['subreddit']}: overall {r['overall_pct_negative']}% neg | "
                     f"high-engagement {r['high_engagement_pct_negative']}% neg | "
                     f"low-engagement {r['low_engagement_pct_negative']}% neg")
    lines.append("")

    text = "\n".join(lines)
    with open(f"{PROCESSED}/sentiment_summary.txt", "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


def main():
    df = load()
    trend = build_trend_table(df)
    eng = engagement_split(df)
    trend.to_csv(f"{PROCESSED}/sentiment_trends.csv", index=False)
    plot(trend)
    write_summary(df, trend, eng)


if __name__ == "__main__":
    main()
