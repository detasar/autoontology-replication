"""Render the number, latency and elapsed time of the local TURSpider calls."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


INK = "#172334"
MUTED = "#536172"
LINE = "#CCD0CD"
MODEL = "#00665D"
REMAINDER = "#D8C6AD"
TINT = "#DCEDE5"


def clock_time(seconds):
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours} h {minutes:02d} min"


def render(root, output):
    workload = json.loads((root / "results/turspider/local-workload.json").read_bytes())
    raw, compiled = (workload["answer_arms"][key] for key in ("raw", "ontology"))
    raw_model, compiled_model = (r["successful_requests_elapsed_by_layer"]["model"] for r in (raw, compiled))
    answer_increase = compiled["stage_wall_seconds"] - raw["stage_wall_seconds"]
    model_increase = compiled_model["sum_seconds"] - raw_model["sum_seconds"]
    remaining_increase = answer_increase - model_increase
    assert 0 < remaining_increase < model_increase and compiled_model["n"] < raw_model["n"]

    figure = plt.figure(figsize=(12, 8.2), facecolor="#FFFEFA")
    ax = figure.add_axes((.043, .048, .914, .909), xlim=(0, 100), ylim=(0, 100))
    ax.set_axis_off()

    def label(x, y, value, size, *, color=INK, bold=False, align="left"):
        ax.text(x, y, value, fontsize=size, color=color, va="center", ha=align,
                fontweight="bold" if bold else "normal",
                family="DejaVu Serif" if size >= 24 else "DejaVu Sans")

    def heading(letter, y, title):
        label(0, y, letter, 17, color=MODEL, bold=True)
        label(5.5, y, title, 17, bold=True)

    title = "Why the TURSpider run took longer"
    label(0, 98, title, 25.5, bold=True)
    label(0, 92, "1,034 questions · same local model and Mac · raw and compiled runs executed sequentially",
          12.5, color=MUTED)

    heading("A", 84.9, "The compiled arm made fewer calls at higher median latency")
    cards = (
        (0, "Successful generation calls", f"{raw_model['n']:,}  →  {compiled_model['n']:,}"),
        (51.5, "Median successful call duration",
         f"{raw_model['p50_seconds']:.2f} s  →  {compiled_model['p50_seconds']:.2f} s"),
    )
    for x, name, value in cards:
        ax.add_patch(FancyBboxPatch((x, 66.8), 47.8, 12.3, boxstyle="round,pad=0,rounding_size=1",
                                   facecolor=TINT, edgecolor="none"))
        label(x + 2.2, 75.15, name, 12.7, bold=True)
        label(x + 2.2, 70.75, value, 20.1, color=MODEL, bold=True)
    raw_sql, comp_sql = (a["tool_sums"]["sql_runs"] for a in (raw, compiled))
    label(0, 62.7, f"SQLite executions also fell, from {raw_sql:,} to {comp_sql:,}.", 12, color=MUTED)
    ax.hlines(58.8, 0, 99.3, color=LINE, linewidth=1.1)

    heading("B", 54.45, "Successful calls explain most of the added time")
    for x, text, col in ((20, "Successful model-call time", MODEL), (63, "Other stage time", REMAINDER)):
        ax.add_patch(Rectangle((x, 47.7), 2.25, 2, facecolor=col, edgecolor="none"))
        label(x + 3.2, 48.7, text, 11.6, color=MUTED)
    left, span, limit = 20, 66.8, 16 * 3600
    for hour in (0, 4, 8, 12, 16):
        x = left + span * hour / 16
        ax.vlines(x, 27.1, 45, linewidth=.55, color=LINE)
        label(x, 25.05, f"{hour} h", 10.7, color=MUTED, align="center")
    for y, arm, r, model in ((41.7, "Raw catalog", raw, raw_model),
                             (33.4, "Compiled catalog", compiled, compiled_model)):
        stage_secs, model_secs = r["stage_wall_seconds"], model["sum_seconds"]
        label(0, y, arm, 12.05, bold=True)
        size = span * model_secs / limit
        remaining = span * (stage_secs - model_secs) / limit
        ax.add_patch(Rectangle((left, y - 2.25), size, 4.5, facecolor=MODEL, edgecolor="none"))
        ax.add_patch(Rectangle((left + size, y - 2.25), remaining, 4.5, facecolor=REMAINDER, edgecolor="none"))
        label(99.1, y, clock_time(stage_secs), 12.9, bold=True, align="right")

    ax.add_patch(FancyBboxPatch((0, 7.1), 99.3, 13.9, boxstyle="round,pad=0,rounding_size=1",
                               facecolor=TINT, edgecolor="none"))
    label(2.2, 16.9, f"The compiled answer stage took {answer_increase / 60:.2f} minutes longer",
          14.7, bold=True)
    label(2.2, 11.1, f"{model_increase / 60:.2f} more minutes in successful model calls  +  "
          f"{remaining_increase / 60:.2f} more minutes elsewhere in the stage", 12.2, color=MUTED)
    compilation = workload["compilation"]["stage_wall_seconds"]
    label(0, 2.65, f"Catalog compilation took {clock_time(compilation)} separately. The bars show only answer stages.",
          11.2, color=MUTED)

    output.mkdir(parents=True, exist_ok=True)
    stem = output / "turspider-local-workload"
    figure.savefig(stem.with_suffix(".png"), dpi=160, facecolor="#FFFEFA")
    figure.savefig(stem.with_suffix(".pdf"), facecolor="#FFFEFA",
                   metadata={"CreationDate": None, "ModDate": None, "Title": title})
    plt.close(figure)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=Path("."))
    cli.add_argument("output", nargs="?", type=Path, default=Path("media/figures"))
    args = cli.parse_args()
    render(args.root, args.output)
