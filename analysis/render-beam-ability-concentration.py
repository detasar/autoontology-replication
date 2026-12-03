"""Compare how two groups of BEAM abilities contribute to the fixed-reader result."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


PAPER = "#F8F5ED"
INK = "#18323A"
MUTED = "#586B6D"
LINE = "#D8D5CB"
FOCUS = "#0C716B"
OTHER = "#D8C89F"
TITLE = "Where did the fixed-reader BEAM gain come from?"


def render(root, output):
    source = root / "results/beam/terra-full/ability-concentration.json"
    result = json.loads(source.read_text())
    groups = [result["groups"][key] for key in ("dates_and_updates", "other_abilities")]
    names = ("Dates and updates", "Other eight abilities")
    total = result["overall_assigned"]["n"]
    gain = result["overall_assigned"]["delta"] * 100
    counts = [group["n"] for group in groups]
    points = [group["contribution_to_400_question_mean_rubric_points"] for group in groups]

    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    fig, canvas = plt.subplots(figsize=(12, 6.4), facecolor=PAPER)
    fig.subplots_adjust(left=.045, right=.955, bottom=.075, top=.90)
    canvas.set(xlim=(0, 100), ylim=(0, 100))
    canvas.set_axis_off()

    def label(x, y, value, size, *, color=INK, bold=False, align="left"):
        canvas.text(x, y, value, fontsize=size, color=color, va="center", ha=align,
                    fontweight="bold" if bold else "normal")

    canvas.text(0, 98, TITLE, fontsize=23.5, color=INK, va="center", ha="left",
                fontweight="bold", fontfamily="DejaVu Serif")
    label(0, 91, f"Dates and updates contribute +{points[0]:.2f} of the +{gain:.2f} rubric points.",
          12.2, color=FOCUS, bold=True)
    label(0, 85.8, f"BEAM fixed reader · {total} questions · 20 histories · graph + vector vs vector alone",
          10.8, color=MUTED)
    label(0, 80.8, "EXPLORATORY GROUPING · selected after scoring", 9.4, color="#A84E36", bold=True)
    for x, name, shade in zip((25, 55), names, (FOCUS, OTHER), strict=True):
        canvas.add_patch(Rectangle((x, 72.5), 2.2, 3.2, facecolor=shade, edgecolor="none"))
        label(x + 3.1, 74.1, name, 12, bold=True)

    bars = (
        (64, "Assigned questions", counts, total, lambda value: str(value)),
        (51, f"Overall gain\n+{gain:.2f} rubric points", points, gain, lambda value: f"+{value:.2f} points"),
    )
    for y, row_label, amounts, scale, units in bars:
        label(0, y, row_label, 12, bold=True)
        left = 25
        for value, shade, fore in zip(amounts, (FOCUS, OTHER), ("white", INK), strict=True):
            width = 73 * value / scale
            canvas.add_patch(Rectangle((left, y - 4.1), width, 8.2, facecolor=shade, edgecolor="none"))
            label(left + width / 2, y, units(value), 12, color=fore, bold=True, align="center")
            left += width
    canvas.hlines(42.7, 0, 98, color=LINE, linewidth=1)
    canvas.text(0, 37.5, "Within-group score change", fontsize=16.8, color=INK, va="center", ha="left",
                fontweight="bold", fontfamily="DejaVu Serif")
    label(45, 31.7, "Vector alone  →  Graph + vector", 11.4, color=MUTED, align="center")
    label(81.5, 31.7, "Rubric points (95% history interval)", 10.8, color=MUTED, align="center")
    for y, name, group in zip((24, 14), names, groups, strict=True):
        label(0, y, f"{name} · {group['n']} questions", 12.2, bold=True)
        before, after = group["control"] * 100, group["treatment"] * 100
        lower, upper = [value * 100 for value in group["bootstrap_95"]]
        label(45, y, f"{before:.2f}  →  {after:.2f} / 100", 12.7, align="center")
        label(81.5, y, f"{100 * group['delta']:+.2f}  [{lower:+.2f}, {upper:+.2f}]", 13.1,
              color=FOCUS, bold=True, align="center")
    canvas.hlines(7.5, 0, 98, color=LINE, linewidth=1)
    label(0, 3.2, "Intervals resample paired histories. Components are rounded independently; this split is descriptive, not causal.",
          9.5, color=MUTED)

    output.mkdir(parents=True, exist_ok=True)
    name = output / "beam-ability-concentration"
    fig.savefig(name.with_suffix(".png"), dpi=160, facecolor="white")
    fig.savefig(name.with_suffix(".pdf"), facecolor="white",
                metadata={"CreationDate": None, "ModDate": None, "Title": TITLE})
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=Path("."))
    cli.add_argument("output", nargs="?", type=Path, default=Path("media/figures"))
    args = cli.parse_args()
    render(args.root, args.output)
