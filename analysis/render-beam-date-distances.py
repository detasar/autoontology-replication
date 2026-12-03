"""Plot shortest-path reach in the frozen BEAM graph and the date-rule replay."""

from itertools import accumulate
from pathlib import Path
import json
import sys

root = Path(sys.argv[1])
output = Path(sys.argv[2])
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

PAPER, ink, teal, ochre, rust = "#F8F5ED", "#18323A", "#0C716B", "#B7832F", "#A84E36"
muted, grid = "#586B6D", "#D8D5CB"
data = json.loads((root / "results/structure/beam-temporal-path-length.json").read_bytes())
stored = data["distances"]["stored"]
replay = data["distances"]["replay rules and stored model links"]
restored = data["newly_reachable_after_replay_and_saved_model_links"]
denominator = stored["eligible_pairs"]
assert replay["eligible_pairs"] == denominator
assert replay["reachable"] - stored["reachable"] == restored["reachable"]
assert len(data["by_history"]) == 20

steps = list(range(replay["max_edges"] + 1))


def cumulative_share(measurement):
    counts = [measurement["histogram"].get(str(step), 0) for step in steps]
    assert sum(counts) == measurement["reachable"]
    return [count / denominator for count in accumulate(counts)]


plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
fig = plt.figure(figsize=(8, 5.2), facecolor=PAPER)
ax = fig.add_axes([0.113, 0.284, 0.834, 0.452], facecolor=PAPER)
ax.set_axisbelow(True)
ax.grid(axis="y", color=grid, linewidth=0.7)
ax.step(steps, cumulative_share(replay), where="post", color=teal, linewidth=2.3)
ax.step(steps, cumulative_share(stored), where="post", color=ochre, linewidth=1.8)
ax.set(xlim=(0, 44), ylim=(0, 1.04), xticks=[0, 5, 10, 15, 20, 25, 30, 35, 40],
       yticks=[0, 0.25, 0.5, 0.75, 1])
ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
ax.tick_params(length=3, labelsize=9.4, colors=muted)
ax.spines[["top", "right"]].set_visible(False)
ax.spines[["bottom", "left"]].set_color(grid)
ax.set_xlabel("Maximum length of the shortest path (directed precedence links)",
              labelpad=9, fontsize=10.4, color=ink)

for measurement, xpos, ypos, heading, hue in [
    (replay, 20.5, 0.895, "Date-rule replay with stored model links", teal),
    (stored, 20.5, 0.393, "Stored graph", ochre),
]:
    reached = measurement["reachable"]
    share = 100 * reached / denominator
    percent = f"{share:.0f}%" if share == 100 else f"{share:.1f}%"
    ax.text(xpos, ypos, heading, color=hue, fontsize=10.0, weight="bold", va="top")
    ax.text(xpos, ypos - 0.08, f"{reached:,} pairs connected ({percent})",
            color=hue, fontsize=9.5, va="top")

fig.text(0.046, 0.956, "Could stored dates reconnect earlier-to-later events?",
         color=ink, fontsize=17.7, weight="bold", va="top", fontfamily="DejaVu Serif")
fig.text(0.047, 0.885,
         f"Yes: reachable pairs rise from {100*stored['reachable']/denominator:.1f}% to 100% in this rule replay.",
         color=teal, fontsize=10.2, weight="bold")
fig.text(0.047, 0.850,
         f"Read-only graph replay · {denominator:,} distinct-date pairs in 20 histories · no answers or scores rerun",
         color=muted, fontsize=9.35)
fig.text(0.047, 0.769, "Cumulative share of all eligible event pairs", color=ink, fontsize=10.3, weight="bold")
fig.add_artist(plt.Line2D([0.047, 0.947], [0.172, 0.172], transform=fig.transFigure,
                         color=grid, linewidth=0.8))
fig.text(0.047, 0.128, f"Newly connected by the replay: {restored['reachable']:,} pairs", color=ink, fontsize=10.0, weight="bold")
fig.text(0.047, 0.088,
         f"{restored['direct']:,} direct  ·  {restored['median_edges']} links at the median"
         f"  ·  {restored['p90_edges']} links at the 90th percentile"
         f"  ·  {restored['max_edges']} links on the longest route",
         color=muted, fontsize=9.75)
fig.text(0.047, 0.037, "Structural reach only: connectivity does not establish that a reader finds or answers from a passage.",
         color=rust, fontsize=8.8)

fig.savefig(output / "beam-date-path-length.png", dpi=225)
fig.savefig(output / "beam-date-path-length.pdf", metadata={"ModDate": None, "CreationDate": None})
plt.close(fig)
