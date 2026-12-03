"""Plot a source-only audit of all 40 paired BEAM navigation questions.

The input contains approved numeric and categorical trace annotations only.
Neither source passages nor replies belong in this input. The consolidation
must already have verified judgments against the sealed model inputs.
"""
import argparse
import json
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

INK, MUTED, RULE = "#172334", "#536172", "#CCD0CD"
PAPER, PETROL, OCHRE = "#FFFEFA", "#00665D", "#805220"
ARMS = {"vector": OCHRE, "graph": PETROL}
MARKERS = {"answer": "o", "insufficient": "s", "operational": "x"}
REFERENCES = {"answerable", "insufficient", "unresolved"}
VISIBILITY = {"sufficient", "insufficient", "unresolved", "disputed", "missing", None}
ONSET = {"exact", "bound", "none_established", "missing", "disputed"}
STOP_ANNOTATION = {"unresolved": "·", "disputed": "±", "missing": "?"}
REFERENCE_SUFFIX = {"answerable": "", "insufficient": " †", "unresolved": " ‡"}


def load(path, fixture=False):
    data = json.loads(path.read_text())
    assert set(data) == {"status", "pairs"}
    assert data["status"] == ("layout_fixture" if fixture else "verified")
    pairs = data["pairs"]
    assert isinstance(pairs, list) and len(pairs) == 40
    assert len({pair["label"] for pair in pairs}) == 40
    fields = {"end", "end_decision", "at_stop", "first_cumulative", "first_joint",
              "onset", "confirmed_original_pages"}
    for pair in pairs:
        assert set(pair) == {"label", "reference", "episodes"}
        assert pair["reference"] in REFERENCES
        assert set(pair["episodes"]) == set(ARMS)
        for trace in pair["episodes"].values():
            assert set(trace) == fields
            assert trace["end"] in MARKERS
            assert trace["at_stop"] in VISIBILITY
            assert trace["onset"] in ONSET
            assert type(trace["end_decision"]) is int and trace["end_decision"] >= 0
            assert type(trace["confirmed_original_pages"]) is int and trace["confirmed_original_pages"] >= 0
            assert (trace["first_cumulative"] is not None) == (trace["onset"] in {"exact", "bound"})
            if trace["end"] == "operational":
                assert trace["at_stop"] is None
            else:
                assert trace["end_decision"] > 0 and trace["at_stop"] is not None
            for key in ("first_cumulative", "first_joint"):
                if trace[key] is not None:
                    assert type(trace[key]) is int and 0 < trace[key] <= trace["end_decision"]
    return pairs


def trace_markers(ax, y, trace, color, nudge):
    stop = trace["end_decision"]
    line = RULE if trace["confirmed_original_pages"] else "#949D9A"
    style = "-" if trace["confirmed_original_pages"] else ":"
    ax.hlines(y, 0, stop, color=line, linewidth=.75, linestyle=style)
    cumulative = trace["first_cumulative"]
    joint = trace["first_joint"]
    if cumulative is not None:
        onset_mark = "D" if trace["onset"] == "exact" else "<"
        marker_y = y + nudge if cumulative in {joint, stop} else y
        ax.scatter(cumulative, marker_y, facecolor=PAPER, edgecolor=color, marker=onset_mark,
                   s=16, linewidth=.9, zorder=4)
    if joint is not None:
        if joint < stop:
            ax.scatter(joint, y, color=color, marker="|", s=48, linewidth=1.2, zorder=4)
    marker = MARKERS[trace["end"]]
    state = trace["at_stop"]
    if marker == "x":
        ax.scatter(stop, y, color=color, marker=marker, s=22, linewidth=1.10, zorder=5)
        return
    face = color if state == "sufficient" else PAPER
    ax.scatter(stop, y, facecolor=face, edgecolor=color, marker=marker, s=20, linewidth=1.06, zorder=5)
    if state in STOP_ANNOTATION:
        ax.text(stop, y-.016, STOP_ANNOTATION[state], color=color, fontsize=4.8,
                ha="center", va="center", zorder=6, fontweight="bold")


def plot(pairs, path, fixture=False):
    mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.color": INK})
    fig = plt.figure(figsize=(10.7, 9.5), facecolor=PAPER)
    fig.text(.047, .960, "When enough evidence reached each search agent",
             family="DejaVu Serif", size=22, weight="bold", va="top")
    scope = ("Layout fixture · invented values" if fixture else
             "BEAM source audit · 40 prespecified questions, paired passage and graph searches")
    fig.text(.048, .918, scope, color=MUTED, size=11, va="top")
    max_step = max(row["end_decision"] for p in pairs for row in p["episodes"].values())
    extent = max(4, max_step)
    tick = 4
    ticks = [0, 1, 2]
    while tick <= extent:
        ticks.append(tick)
        tick *= 2
    for i, block in enumerate((pairs[:20], pairs[20:])):
        ax = fig.add_axes([.126 + .454 * i, .206, .362, .632])
        ax.patch.set_alpha(0)
        ax.set_xscale("symlog", base=2, linthresh=2)
        ax.set(xlim=(0, 1.18 * extent + .35), ylim=(19.67, -.65), xticks=ticks,
               xticklabels=[str(n) for n in ticks])
        ax.spines[["left", "top", "right"]].set_visible(False)
        ax.spines["bottom"].set_color(RULE)
        ax.tick_params(axis="both", colors=MUTED, length=0, labelsize=8, pad=6)
        labels = [pair["label"] + REFERENCE_SUFFIX[pair["reference"]] for pair in block]
        ax.set_yticks(range(20), labels, fontfamily="DejaVu Sans Mono")
        ax.grid(axis="x", color=RULE, alpha=.65, linewidth=.7)
        for j, pair in enumerate(block):
            if j % 2:
                ax.axhspan(j-.5, j+.5, color="#F1EFE6", lw=0, zorder=0)
            for yi, arm, nudge in ((j-.155, "vector", -.12), (j+.155, "graph", .12)):
                trace_markers(ax, yi, pair["episodes"][arm], ARMS[arm], nudge)
        ax.set_xlabel("Model decision number · log spacing beyond 2", fontsize=9.0, color=MUTED, labelpad=9)

    def label(marker, text, color=INK, face=PAPER, width=0):
        return Line2D([], [], marker=marker, color=color, markerfacecolor=face,
                      markersize=5.8, linewidth=width, label=text)

    traces = [t for pair in pairs for t in pair["episodes"].values()]
    upper = [label(None, "Passage vectors (top)", OCHRE, OCHRE, 2),
             label(None, "Graph search (bottom)", PETROL, PETROL, 2),
             label("D", "First cumulative support"),
             label("|", "Support first visible together")]
    if any(t["onset"] == "bound" for t in traces):
        upper.append(label("<", "Cumulative onset bound"))
    lower = [label("o", "Answer"), label("s", "Abstention"),
             label("o", "Sufficient evidence at stop", PETROL, PETROL)]
    if any(t["end"] == "operational" for t in traces):
        lower.append(label("x", "Operational end"))
    fig.legend(handles=upper, loc="upper left", bbox_to_anchor=(.045, .891),
               ncol=len(upper), frameon=False, fontsize=8.85, columnspacing=1.13)
    fig.legend(handles=lower, loc="lower left", bbox_to_anchor=(.045, .100),
               ncol=len(lower), frameon=False, fontsize=9.3, columnspacing=1.45)
    active_annotations = {"unresolved":"· unresolved", "disputed":"± disagreement", "missing":"? missing review"}
    annotations = [wording for state,wording in active_annotations.items() if any(t["at_stop"]==state for t in traces)]
    note = "An empty stop marker indicates insufficient visible evidence."
    if annotations:
        note += " Extra marks indicate " + ", ".join(annotations) + "."
    fig.text(.050, .083, note, color=MUTED, fontsize=8.55)
    fig.text(.050, .057, "Cumulative support uses all passages seen so far. Offset marks at the same horizontal position occurred at the same decision.",
             color=MUTED, fontsize=8.55)
    fig.text(.050, .031, "† The full history was judged insufficient. ‡ Its status was unresolved. Untagged questions were answerable from their history.",
             color=MUTED, fontsize=8.55)
    fig.savefig(path.with_suffix(".pdf"), metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(path.with_suffix(".png"), dpi=190)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("audit", type=Path)
    cli.add_argument("output_stem", type=Path)
    cli.add_argument("--layout-fixture", action="store_true")
    args = cli.parse_args()
    plot(load(args.audit, args.layout_fixture), args.output_stem, args.layout_fixture)
