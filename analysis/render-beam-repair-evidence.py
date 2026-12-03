"""Show the stored repair report, saved reader inputs and feasible source swap."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


PAPER = "#F8F5ED"
INK = "#18323A"
MUTED = "#586B6D"
LINE = "#D8D5CB"
GREEN = "#0C716B"
OCHRE = "#B7832F"
RED = "#A84E36"
TINT = "#E6EFEB"


def repair_report(root):
    results = root / "results"
    case = next(row for row in json.loads(
        (results / "beam/terra-full/case-audit.json").read_bytes()
    )["cases"] if row["case"] == "loss-05")
    replay = json.loads((results / "beam/source-capacity.json").read_bytes())
    bounds = replay["limits"]
    capacity = next(row for row in replay["observations"] if row["case"] == case["case"])
    relations = json.loads((results / "structure/beam-case-witness-citations.json").read_bytes())
    witness = relations["cases"][case["case"]]
    source = next(row for row in witness["witnesses"] if row["packet_index"] == capacity["added_packet"])
    assert case["vector_score"] == witness["vector_score"]
    assert case["graph_vector_score"] == witness["graph_assisted_score"]
    assert source["selected_by_fixed_vector_reader"] and not source["selected_by_fixed_graph_assisted_reader"]
    assert capacity["observed"]["original_turns"] == case["graph_vector_selected_turns"]
    for metric, maximum in bounds.items():
        assert capacity["observed"][metric] <= maximum < capacity["add_only"][metric]
        assert capacity["deterministic_example"][metric] <= maximum
    return case, source, capacity, bounds


def render(root, output):
    case, source, capacity, bounds = repair_report(root)
    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    figure = plt.figure(figsize=(12, 8.6), facecolor=PAPER)
    ax = figure.add_axes((.043, .048, .914, .907), xlim=(0, 100), ylim=(0, 100))
    ax.set_facecolor(PAPER)
    ax.set_axis_off()

    def label(x, y, value, size, *, color=INK, bold=False, align="left"):
        ax.text(x, y, value, fontsize=size, color=color, va="center", ha=align,
                fontweight="bold" if bold else "normal")

    def heading(letter, y, text):
        label(0, y, letter, 17, color=GREEN, bold=True)
        label(5.5, y, text, 17, bold=True)

    title = "The graph cited a repair report the reader missed"
    ax.text(0, 98, title, fontsize=22, color=INK, va="center", ha="left",
            fontweight="bold", fontfamily="DejaVu Serif")
    label(0, 92.4, f"One scored loss: {case['vector_score']:.3f} → {case['graph_vector_score']:.2f} · {source['citing_nodes']} graph nodes cite the omitted report.",
          12.2, color=RED, bold=True)
    label(0, 88.2, "BEAM fixed reader · one selected pair from 400 questions · saved outputs plus a separate capacity replay",
          10.1, color=MUTED)

    heading("A", 82.4, "The history contains a report and a later denial")
    ax.add_patch(FancyBboxPatch((0, 69), 47.8, 10.1, boxstyle="round,pad=0,rounding_size=1",
                               facecolor=TINT, edgecolor="none"))
    ax.add_patch(FancyBboxPatch((56, 69), 43, 10.1, boxstyle="round,pad=0,rounding_size=1",
                               facecolor="#f4f6f7", edgecolor="none"))
    label(2, 75.7, f"Earlier firsthand report · packet {source['packet_index']}", 12.8, bold=True)
    label(2, 72.1, "The user reported a successful fix and its measured effect.", 10.8, color=MUTED)
    ax.annotate("", (54.4, 74), (49.1, 74), arrowprops={"arrowstyle": "->", "color": MUTED})
    label(58, 75.7, "Later denial", 12.8, bold=True)
    label(58, 72.1, "The history also contained a denial that the fix worked.", 10.8, color=MUTED)
    label(0, 64.9, f"{source['citing_links']} stored graph links also cite packet {source['packet_index']}.",
          12.2, color=MUTED)
    ax.hlines(61.2, 0, 99.3, color=LINE, linewidth=1.1)

    heading("B", 57.4, "Scored example · what the original readers received")
    column = (0, 29, 49, 63, 97.7)
    for x, name in zip(column, ("Context", "First report", "Later denial", "Saved answer", "Score (0–1)"), strict=True):
        label(x, 52.3, name, 11.9, bold=True, align="right" if x == column[-1] else "left")
    rows = (
        (46.4, "Vector search", case["vector_selected_turns"], True,
         "Described both accounts", case["vector_score"]),
        (39.0, "Graph-assisted search", case["graph_vector_selected_turns"], False,
         "Could not confirm the fix", case["graph_vector_score"]),
    )
    for y, arm, turns, shown, answer, grade in rows:
        ax.add_patch(Rectangle((0, y - 2.9), 99.3, 5.8, facecolor="#f3f6f6", edgecolor="none"))
        label(1, y + 1.1, arm, 12, bold=True)
        label(1, y - 1.35, f"{turns} original turns", 9.7, color=MUTED)
        label(column[1], y, "Shown" if shown else "Omitted", 11.9,
              bold=True, color=GREEN if shown else RED)
        label(column[2], y, "Shown", 11.9, bold=True, color=GREEN)
        label(column[3], y, answer, 11.5)
        label(column[4], y, f"{grade:.3f}".rstrip("0"), 14, bold=True, align="right")
    ax.hlines(34.15, 0, 99.3, color=LINE, linewidth=1.1)

    heading("C", 30.25, "Read-only capacity replay · a source swap makes room")
    label(5.5, 25.8, f"Input limits were {bounds['original_turns']} original turns and "
          f"{bounds['rendered_characters']:,} rendered characters.", 12, color=MUTED)
    removed_turn, = capacity["deterministic_example"]["removed_source_turns"]
    names = (("Saved graph-assisted input", "observed", "Report omitted"),
             ("Add the first report", "add_only", "Exceeds both limits"),
             (f"Replace turn {removed_turn} with the report", "deterministic_example", "Fits both limits"))
    for x, title in zip((5.5, 51, 65, 81), ("Allocation", "Turns", "Characters", "Replay outcome"), strict=True):
        label(x, 20.5, title, 11.6, bold=True)
    for y, (name, key, report) in zip((16.2, 12.1, 8), names, strict=True):
        sample = capacity[key]
        ax.hlines(y - 2.2, 5.5, 99.3, color=LINE, linewidth=.55)
        label(5.5, y, name, 11.9)
        label(51, y, f"{sample['original_turns']}", 11.8)
        label(65, y, f"{sample['rendered_characters']:,}", 11.8)
        label(81, y, report, 10.7, color={"observed": MUTED, "add_only": RED,
                                         "deterministic_example": GREEN}[key])
    label(0, 1.9, "The replay tests capacity only; it does not rerun an answer or revise the original grades.",
          10.8, color=RED)

    output.mkdir(parents=True, exist_ok=True)
    stem = output / "beam-repair-evidence"
    figure.savefig(stem.with_suffix(".png"), dpi=160, facecolor="white")
    figure.savefig(stem.with_suffix(".pdf"), facecolor="white",
                   metadata={"CreationDate": None, "ModDate": None, "Title": title})
    plt.close(figure)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=Path("."))
    cli.add_argument("output", nargs="?", type=Path, default=Path("media/figures"))
    args = cli.parse_args()
    render(args.root, args.output)
