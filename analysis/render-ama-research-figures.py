"""Render the software-memory graph census from the archived histories."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "media/figures"
INK, TEAL, MUTED = "#172334", "#00665D", "#536172"
RULE, PALE, OCHRE = "#CCD0CD", "#EFECE3", "#805220"
matplotlib.rcParams.update({
    "font.family": "DejaVu Sans", "pdf.fonttype": 42, "svg.fonttype": "none",
    "figure.facecolor": "#FFFEFA", "axes.facecolor": "#FFFEFA",
})


def data(name):
    return json.loads((ROOT / name).read_text())


def canvas(height):
    fig = plt.figure(figsize=(8, height / 100))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 800), ylim=(height, 0), aspect="equal")
    ax.axis("off")
    return fig, ax


def label(ax, x, y, value, size=10.3, color=INK, bold=False, ha="left"):
    ax.text(x, y, value, fontsize=size, color=color, weight="bold" if bold else "normal",
            ha=ha, va="center", linespacing=1.20)


def line(ax, start, end, color=RULE, lw=1):
    ax.plot([start[0], end[0]], [start[1], end[1]], color=color, lw=lw,
            solid_capstyle="butt", zorder=1)


def section(ax, letter, y, title):
    label(ax, 35, y, letter, 11.5, TEAL, True)
    label(ax, 62, y, title, 12, INK, True)


def output(fig, stem):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / (stem + ".png"), dpi=225)
    fig.savefig(OUT / (stem + ".pdf"), metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)


def graph_census():
    census = data("results/structure/ama-accepted-graphs.json")
    rows = sorted(census["histories"], key=lambda row: row["active_edges"])
    totals = census["totals"]
    accepted = census["accepted_histories"]
    eligible = census["eligible_histories"]
    failed = census["failed_history"]
    groups = [len(row["refinement_components"]) for row in rows]
    cyclic = sum(count > 0 for count in groups)
    assert len(rows) == accepted and eligible - accepted == 1
    assert totals["histories_with_refinement_cycles"] == cyclic
    for field in ("nodes", "active_edges"):
        assert sum(row[field] for row in rows) == totals[field]
    assert census["structure_inspection_before_answers"]

    fig, ax = canvas(635)
    ax.text(35, 37, f"{cyclic} software histories contain refinement cycles",
            family="DejaVu Serif", fontsize=17.8, weight="bold", color=INK, va="center")
    label(ax, 35, 71, f"AMA-Bench · {eligible} eligible histories · each column is one of {accepted} completed graphs",
          10.2, MUTED)
    section(ax, "A", 113, "Graph size, sorted by the number of active links")
    xs = [104 + i * (648 / (accepted - 1)) for i in range(accepted)]
    for field, title, y_title, base, height, ticks, color in (
        ("active_edges", "Active links", 150, 251, 86, (0, 175, 350), TEAL),
        ("nodes", "Nodes", 286, 376, 72, (0, 50, 100), OCHRE),
    ):
        label(ax, 35, y_title, title, 10.6, INK, True)
        label(ax, 764, y_title, f"{totals[field]:,} total", 10.3, MUTED, ha="right")
        maximum = ticks[-1]
        for tick in ticks:
            yy = base - height * tick / maximum
            label(ax, 78, yy, str(tick), 9.0, MUTED, ha="right")
            line(ax, (90, yy), (764, yy), RULE, 0.75)
        for x, row in zip(xs, rows, strict=True):
            h = row[field] * height / maximum
            ax.add_patch(Rectangle((x - 6, base - h), 12, h, color=color, lw=0, zorder=2))

    section(ax, "B", 421, f"{sum(groups)} cyclic refinement groups across {cyclic} histories")
    label(ax, 35, 451, "Groups per history", 9.4, MUTED, True)
    for x, row, count in zip(xs, rows, groups, strict=True):
        ax.add_patch(Rectangle((x - 11, 472), 22, 26, lw=0,
                               facecolor=TEAL if count else PALE))
        label(ax, x, 485, str(count), 10.2, "white" if count else MUTED, True, "center")
        label(ax, x, 516, str(int(row["history"].split("-")[1])), 9.0, MUTED, ha="center")
    label(ax, 35, 516, "History", 9.2, MUTED, True)
    label(ax, 35, 548, "Each group contains claims connected by refinement paths that return to their starting point.",
          9.8, MUTED)
    line(ax, (35, 572), (765, 572))
    label(ax, 35, 597, f"History {int(failed['case'].split('-')[1])}", 10.6, INK, True)
    label(ax, 160, 597, f"Build stopped after intake of {failed['intake_packets']} passages. Graph counts unavailable.",
          9.9, MUTED)
    output(fig, "ama-graph-census")


if __name__ == "__main__":
    graph_census()
