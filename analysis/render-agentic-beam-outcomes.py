"""Render quality and decision effort from two reports of the same sealed run."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, PercentFormatter, ScalarFormatter


COLORS = {"vector": "#4c687b", "graph": "#146c66"}
LABELS = {"vector": "Passage vectors", "graph": "Graph nodes and links"}
INK = "#172e39"
MUTED = "#49626d"
LINE = "#d5dfe2"


def render(grading_path, effort_path, output, preview=False):
    grades = json.loads(grading_path.read_text())
    effort = json.loads(effort_path.read_text())
    assert grades["status"] == "COMPLETE"
    assert effort["recorded_run_status"] in {"complete", "complete_with_operational_failures"}
    assert grades["evidence"]["evidence_sha256"] == effort["evidence_sha256"]
    score = grades["paired"]
    n = score["n"]
    assert n == grades["matched_questions"] == effort["selected_pairs"] == 200
    assert score["better"] + score["worse"] + score["ties"] == n
    assigned = effort["cohorts"]["assigned"]
    assert assigned["pairs"] == n
    fig = plt.figure(figsize=(11.6, 8.2), facecolor="#FFFEFA")
    title = "Graph search raised scores and used fewer tools"
    if preview:
        title = "Layout fixture with simulated values"
    fig.text(.055, .947, title, size=21, color=INK, fontweight="bold", fontfamily="DejaVu Serif")
    fig.text(.055, .904, f"{n} paired questions across {score['clusters']} histories · shared starting candidates and decision model",
             size=11.4, color=MUTED)

    fig.text(.055, .843, "A   Answer quality", size=15, color=INK, fontweight="bold")
    marks = fig.add_axes((.265, .656, .635, .149), xlim=(0, 100), ylim=(-.5, 1.5))
    for arm, value, y in (("vector", score["control"], 1), ("graph", score["treatment"], 0)):
        marks.barh(y, 100, height=.42, color="#eaf0f2", zorder=1)
        marks.barh(y, 100 * value, height=.42, color=COLORS[arm], zorder=2)
        marks.text(-3, y, LABELS[arm], ha="right", va="center", color=INK, fontweight="bold", size=11)
        marks.text(103, y, f"{100 * value:.2f}", ha="left", va="center", color=COLORS[arm], fontweight="bold", size=12)
    marks.set_yticks([])
    marks.set_xticks([0, 25, 50, 75, 100])
    marks.tick_params(length=0, pad=5, labelcolor=MUTED)
    marks.set_xlabel("Mean rubric score out of 100", color=MUTED, size=10.4)
    for spine in marks.spines.values():
        spine.set_visible(False)
    lo, hi = [100 * value for value in score["bootstrap_95"]]
    fig.text(.055, .565, f"Graph minus passage search  {100 * score['delta']:+.2f} points  [{lo:+.2f}, {hi:+.2f}]",
             size=11.1, color=INK, fontweight="bold")
    fig.text(.945, .565, f"Graph gained {score['better']}  ·  lost {score['worse']}  ·  tied {score['ties']}",
             size=10.25, color=MUTED, ha="right")

    fig.text(.055, .507, "B   How many decisions each search used", size=15, color=INK, fontweight="bold")
    trace = fig.add_axes((.093, .176, .823, .245))
    maximum = 0
    maxima = {}
    operational = {}
    tool_means = {}
    curves = []
    for arm in ("vector", "graph"):
        observed = assigned["by_arm"][arm]
        assert observed["assignments"] == n
        series = observed["counts"]["attempted_decisions"]
        rows = sorted((int(k), v) for k, v in series["frequencies"].items())
        assert series["missing"] == 0 and sum(v for _, v in rows) == n
        total, spans, fractions = 0, [0], [0.0]
        for decisions, count in rows:
            total += count
            spans.append(decisions)
            fractions.append(total / n)
        maximum = max(maximum, spans[-1])
        maxima[arm] = spans[-1]
        label = f"{LABELS[arm]}  ·  median {series['median']:g}  ·  95th percentile {series['p95']:g}"
        curves.append((arm, spans, fractions, label))
        statuses = observed["normalized_statuses"]
        assert sum(statuses.values()) == n
        natural = statuses.get("answered", 0) + statuses.get("insufficient", 0)
        operational[arm] = n - natural
        tools = observed["counts"]["tool_attempts"]
        assert tools["denominator"] == n and tools["missing"] == 0
        tool_means[arm] = tools["mean"]
    edge = max(4, maximum) * 1.015
    for arm, spans, fractions, label in curves:
        trace.step(spans + [edge], fractions + [1.0], where="post", lw=2.15,
                   color=COLORS[arm], label=label)
    trace.set_ylim(0, 1.035)
    trace.set_xlim(left=0, right=edge)
    trace.yaxis.set_major_locator(FixedLocator([0, .25, .50, .75, 1]))
    trace.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    trace.set_ylabel("Share of episodes ended", size=10.2, color=MUTED)
    axis_title = "Model decisions attempted per episode"
    if maximum > 36:
        ticks = [0, 2, 4]
        while ticks[-1] * 2 <= maximum:
            ticks.append(ticks[-1] * 2)
        trace.set_xscale("symlog", base=2, linthresh=4)
        trace.xaxis.set_major_locator(FixedLocator(ticks))
        trace.xaxis.set_major_formatter(ScalarFormatter())
        axis_title += "  ·  log scale beyond four"
    trace.set_xlabel(axis_title, size=10.4, color=MUTED)
    trace.grid(axis="y", color=LINE, linewidth=.75)
    trace.tick_params(labelcolor=MUTED, color=LINE)
    for edge in ("top", "right"):
        trace.spines[edge].set_visible(False)
    for edge in ("bottom", "left"):
        trace.spines[edge].set_color(LINE)
    trace.legend(loc="lower left", bbox_to_anchor=(0, 1.10), ncol=2,
                 frameon=False, labelcolor=INK, fontsize=9.4)
    fig.text(.055, .084, f"Mean tool attempts per search  ·  passage vectors {tool_means['vector']:.2f}"
             f"  ·  graph {tool_means['graph']:.2f}", size=10.2, color=INK, fontweight="bold")
    fig.text(.055, .052, f"Longest search per arm  ·  passage vectors {maxima['vector']} decisions  ·  graph {maxima['graph']} decisions",
             size=9.8, color=INK, fontweight="bold")
    fig.text(.055, .023, f"Curves include {operational['vector']} passage and {operational['graph']} graph operational endings."
             " The 95% score interval resamples whole histories.", size=9.8, color=MUTED)
    output.mkdir(parents=True, exist_ok=True)
    name = output / ("layout-fixture-only" if preview else "agentic-beam-quality-effort")
    fig.savefig(name.with_suffix(".png"), dpi=160, facecolor="#FFFEFA")
    fig.savefig(name.with_suffix(".pdf"), facecolor="#FFFEFA",
                metadata={"CreationDate": None, "ModDate": None, "Title": title})
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("grades", type=Path)
    cli.add_argument("effort", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--preview", action="store_true")
    args = cli.parse_args()
    render(args.grades, args.effort, args.output, preview=args.preview)
