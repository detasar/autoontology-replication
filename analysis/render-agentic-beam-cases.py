"""Draw the evidence and recorded grade for two independently reviewed searches."""
import argparse
import json
from pathlib import Path
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

PAPER, INK, SOFT = "#FFFEFA", "#172E39", "#47616A"
ARMS = {
    "vector": ("Passage vectors", "#805520", "#F5ECDF"),
    "graph": ("Graph search", "#00665D", "#E6F1EA"),
}


def wrap(text, width):
    return textwrap.fill(text, width=width, break_long_words=False, break_on_hyphens=False)


def case_panel(ax, case):
    ax.set_axis_off()
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.text(.014, .99, case["heading"], size=17.5, family="DejaVu Serif", weight="bold", color=INK, va="top")
    ax.text(.017, .902, wrap(case["question"], 55), color=SOFT, size=11, va="top", linespacing=1.28)
    for position, (key, (name, color, tint)) in zip((.772, .464), ARMS.items(), strict=True):
        arm = case["arms"][key]
        assert type(arm["stop_decision"]) is int and arm["stop_decision"] >= 1
        assert type(arm["score"]) in (int, float) and 0 <= arm["score"] <= 1
        assert arm["outcome"] in {"Answer", "Abstention"}
        ax.add_patch(Rectangle((.014, position-.265), .970, .248, facecolor=tint, edgecolor="none"))
        ax.add_patch(Rectangle((.014, position-.265), .011, .248, facecolor=color, edgecolor="none"))
        ax.text(.046, position-.043, name, size=11.2, color=color, weight="bold", va="top")
        ax.text(.96, position-.043, f"{100*arm['score']:g} / 100", size=11.2, color=color,
                va="top", ha="right", weight="bold")
        ax.text(.046, position-.088, wrap(arm["observed_retrieval"], 59), size=10.4,
                color=INK, va="top", linespacing=1.24)
        ax.text(.046, position-.215, f"{arm['outcome']} at decision {arm['stop_decision']}",
                size=10, color=SOFT, va="top")
    ax.text(.017, .155, wrap(case["interpretation"], 59), size=10.6, color=INK, va="top",
            linespacing=1.28)


def render(source, stem):
    data = json.loads(source.read_text())
    assert data["status"] == "verified_paraphrased_cases"
    cases = data["cases"]
    assert len(cases) == 2 and len({c["label"] for c in cases}) == 2

    plt.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42})
    fig = plt.figure(figsize=(12.8, 6.8), facecolor=PAPER)
    fig.text(.055, .947, "How two search paths changed the evidence in view", size=24,
             family="DejaVu Serif", color=INK, weight="bold", va="top")
    fig.text(.057, .866, "Agent-led BEAM · shared starting passages · observed retrieval and scores",
             size=11.6, color=SOFT, va="top")
    for x, case in zip((.054,.522), cases, strict=True):
        case_panel(fig.add_axes((x,.105,.425,.698)), case)
    fig.text(.058, .047, "Original passages and replies are paraphrased. Grades use the published question rubrics.",
             size=10.6, color=SOFT, va="top")
    fig.savefig(stem.with_suffix(".pdf"), metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(stem.with_suffix(".png"), dpi=190)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case_records", type=Path)
    cli.add_argument("output_stem", type=Path)
    args = cli.parse_args()
    render(args.case_records, args.output_stem)
