"""Render structural reach under relationship masking in the frozen BEAM graphs."""
import json
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "results/structure/agentic-beam-relation-paths.json"
OUT = ROOT / "media/figures"
PAPER = "#F8F5ED"
INK, MUTED, GRID = "#18323A", "#586B6D", "#D8D5CB"
TEAL, AMBER, RUST = "#0C716B", "#B7832F", "#A84E36"
TITLE = "What disappears when subject links are hidden?"


def main():
    report = json.loads(RECORD.read_text(encoding="utf-8"))
    variants = report["variants"]
    rows = (("all_links", "Full stored graph"),
            ("without_precedes", "Hide time-order links"),
            ("without_about", "Hide subject links"),
            ("node_citations_only", "Hide every link"))
    panels = (("any_links", "Follow links", TEAL),
              ("any_links_and_source_lookup", "Follow links and shared sources", AMBER))
    mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})

    fig = plt.figure(figsize=(8.3, 4.64), facecolor=PAPER)
    fig.text(.055, .918, TITLE, color=INK, fontsize=17.4, weight="bold", fontfamily="DejaVu Serif")
    no_subject = variants["without_about"]["reach_by_view"]["any_links"][
        "percent_of_original_graph_cited_passages"]["median"]
    full_links = variants["all_links"]["reach_by_view"]["any_links"][
        "percent_of_original_graph_cited_passages"]["median"]
    fig.text(.055, .866, f"Link-only median reach falls from {full_links:.1f}% to {no_subject:.2f}%.",
             color=TEAL, fontsize=10.4, weight="bold")
    fig.text(.055, .826,
             f"Read-only relationship-mask replay · {report['original_anchor_nodes']:,} starting nodes · {len(report['histories'])} histories · no answer scores",
             color=RUST, fontsize=8.9)
    fig.text(.055, .746, "Graph links retained", color=INK, fontsize=10.0, weight="bold")

    for col, (view, title, color) in enumerate(panels):
        left = .319 + .333 * col
        ax = fig.add_axes([left, .313, .276, .393], facecolor=PAPER)
        ax.set(xlim=(-2, 102), ylim=(3.47, -.52), yticks=[])
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xticklabels(["0", "25", "50", "75", "100%"])
        ax.tick_params(axis="x", labelsize=9.4, length=0, pad=5, colors=MUTED)
        ax.spines[:].set_visible(False)
        ax.grid(axis="x", color=GRID, linewidth=.75)
        ax.set_axisbelow(True)
        fig.text(left, .746, title, color=INK, fontsize=9.8, weight="bold")

        for idx, (variant, label) in enumerate(rows):
            value = variants[variant]["reach_by_view"][view][
                "percent_of_original_graph_cited_passages"]["median"]
            assert 0.0 <= value <= 100.0
            emphasis = variant == "without_about"
            if emphasis:
                ax.axhspan(idx - .42, idx + .42, facecolor="#F1F6F5", zorder=0)
            ax.hlines(idx, 0, value, color=color, linewidth=4.2, alpha=.30)
            ax.scatter(value, idx, color=color, s=54, zorder=3,
                       edgecolor="white", linewidth=.7, clip_on=False)
            at_right = value > 74
            ax.annotate(f"{value:.2f}%" if value < 1 else f"{value:.1f}%",
                        xy=(value, idx), xytext=(-7 if at_right else 7, 0),
                        textcoords="offset points", va="center",
                        ha="right" if at_right else "left", color=INK,
                        fontsize=10.1, weight="bold" if emphasis else "normal")
            if col == 0:
                ax.text(-.957, idx, label, transform=ax.get_yaxis_transform(),
                        va="center", color=INK, fontsize=10.4,
                        weight="bold" if emphasis else "normal", clip_on=False)

    fig.text(.055, .210,
             "Shared-source lookup finds other nodes that cite a passage already known to the search.",
             color=MUTED, fontsize=9.3)
    fig.add_artist(plt.Line2D([.055, .948], [.175, .175], color=GRID,
                              transform=fig.transFigure, lw=.9))
    n = report["original_anchor_nodes"]
    h = len(report["histories"])
    cited = report["original_citations"]
    fig.text(.055, .130,
             f"Offline replay of {n:,} starting nodes in {h} BEAM histories. Marks show medians across nodes.",
             color=MUTED, fontsize=9.35)
    fig.text(.055, .091,
             f"Each share uses the graph-cited passages in the original history. All {cited:,} remain cited after hiding subject links.",
             color=MUTED, fontsize=9.35)
    fig.text(.055, .052,
             "The replay counts reachable passages; it does not show that an agent found, opened, read, or answered from them.",
             color=RUST, fontsize=8.9)

    OUT.mkdir(parents=True, exist_ok=True)
    name = OUT / "beam-relation-paths"
    fig.savefig(name.with_suffix(".png"), dpi=240, metadata={"Title": TITLE})
    fig.savefig(name.with_suffix(".pdf"), metadata={"Title": TITLE, "CreationDate": None, "ModDate": None})
    plt.close(fig)


if __name__ == "__main__":
    main()
