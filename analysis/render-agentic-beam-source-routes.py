"""Render a route census for confirmed original BEAM passage exposures."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = ROOT / "results" / "beam" / "agentic" / "operations.json"
OUT = ROOT / "media" / "figures"
SOURCE_SHA256 = "20ca066695c52a9be76b01f2b03c271d484f1d08f0a4abad2d53898b9d33077b"
EVIDENCE_SHA256 = "7a5efa3487eb92938e51829324aa0bdcfa45e5f7d29258814ca88d6ff0647992"

PAPER = "#F8F5ED"
INK = "#18323A"
MUTED = "#586B6D"
RULE = "#D8D5CB"
PETROL = "#0C716B"
OCHRE = "#B7832F"
RUST = "#A84E36"
PALE_PETROL = "#E5EFEB"
PALE_OCHRE = "#F0E7D2"
PALE_RUST = "#F4E6DF"
TITLE = "Most graph-arm passages came from seeds and node lookup"


def load_census() -> dict:
    raw = SOURCE.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f"Unexpected source SHA-256: {digest}")
    data = json.loads(raw)
    if data["evidence_sha256"] != EVIDENCE_SHA256:
        raise ValueError("The derived evidence digest does not match the verified source.")
    assert data["assignments"] == 400
    vector = data["arms"]["vector"]
    graph = data["arms"]["graph"]

    vector_first = vector["original_passage_exposures_by_first_listing"]
    graph_first = graph["original_passage_exposures_by_first_listing"]
    vector_seeds = vector_first["shared_seed"]
    vector_search = vector_first["search"] + vector_first["expand"]
    graph_seeds = graph_first["shared_seed"]
    graph_nodes = graph_first["node_search"] + graph_first["nodes_for_passage"]
    graph_links = (graph_first["relationship_citation"] + graph_first["relationship_endpoint"]
                   + graph_first["relationship_and_endpoint"])

    assert (vector_seeds, vector_search) == (605, 1125)
    assert (graph_seeds, graph_nodes, graph_links) == (580, 732, 81)
    assert vector_seeds + vector_search == 1730
    assert graph_seeds + graph_nodes + graph_links == 1393
    assert (graph_first["relationship_citation"], graph_first["relationship_endpoint"],
            graph_first["relationship_and_endpoint"]) == (1, 58, 22)
    assert graph["episodes_with_link_listed_original_source"] == 17
    assert graph["episodes_with_operation"]["nonempty_links"] == 41
    assert graph["operation_counts"]["successful_links"] == 103
    assert graph["operation_counts"]["nonempty_links"] == 100
    assert graph["episodes_with_operation"]["nonempty_link_calls_from_prior_edge_endpoint"] == 4
    assert graph["operation_counts"]["relation_filtered_link_calls"] == 0
    return data


def add_box(ax, x, y, width, height, face, edge, radius=0.018):
    box = FancyBboxPatch((x, y), width, height,
                         boxstyle=f"round,pad=0.012,rounding_size={radius}",
                         transform=ax.transAxes, facecolor=face, edgecolor=edge,
                         linewidth=1.0, clip_on=False)
    ax.add_patch(box)
    return box


def render() -> tuple[Path, Path]:
    data = load_census()
    vector = data["arms"]["vector"]
    graph = data["arms"]["graph"]
    vector_first = vector["original_passage_exposures_by_first_listing"]
    graph_first = graph["original_passage_exposures_by_first_listing"]

    vector_seed = vector_first["shared_seed"]
    vector_search = vector_first["search"] + vector_first["expand"]
    graph_seed = graph_first["shared_seed"]
    graph_node = graph_first["node_search"] + graph_first["nodes_for_passage"]
    graph_link = (graph_first["relationship_citation"] + graph_first["relationship_endpoint"]
                  + graph_first["relationship_and_endpoint"])
    vector_total = vector_seed + vector_search
    graph_total = graph_seed + graph_node + graph_link

    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    fig = plt.figure(figsize=(12, 7.35), facecolor=PAPER)
    fig.text(0.055, 0.955, TITLE, color=INK, fontsize=21.5, weight="bold",
             fontfamily="DejaVu Serif", va="top")
    fig.text(0.056, 0.902,
             "Original passages in confirmed model inputs · 200 questions per arm",
             color=PETROL, fontsize=11.2, weight="bold", va="top")
    fig.text(0.056, 0.870,
             "Each passage is assigned to the first route that listed its identifier.",
             color=RUST, fontsize=9.7, va="top")

    fig.text(0.065, 0.815, "A  First recorded source listing", color=INK,
             fontsize=13.0, weight="bold", fontfamily="DejaVu Serif", va="top")
    fig.text(0.065, 0.777, "Passages across 200 searches per arm · counted once per search",
             color=MUTED, fontsize=9.5, va="top")

    ax = fig.add_axes([0.132, 0.395, 0.365, 0.335], facecolor=PAPER)
    ax.set_xlim(0, 2000)
    ax.set_ylim(-0.55, 1.55)
    ax.set_yticks([1, 0], labels=["Vector arm", "Graph arm"])
    ax.tick_params(axis="y", labelsize=10.4, colors=INK, length=0, pad=10)
    ax.set_xticks([0, 500, 1000, 1500, 2000])
    ax.tick_params(axis="x", labelsize=8.8, colors=MUTED, length=3, pad=6)
    ax.grid(axis="x", color=RULE, linewidth=0.75)
    ax.set_axisbelow(True)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(RULE)

    bar_h = 0.38
    for y, seed, searched, linked, total in [
        (1, vector_seed, vector_search, 0, vector_total),
        (0, graph_seed, graph_node, graph_link, graph_total),
    ]:
        left = 0
        for value, color, text_color in ((seed, OCHRE, "white"), (searched, PETROL, "white"),
                                         (linked, RUST, "white")):
            if value == 0:
                continue
            ax.barh(y, value, left=left, height=bar_h, color=color, edgecolor="none", zorder=3)
            if value >= 250:
                ax.text(left + value / 2, y, f"{value:,}", color=text_color, fontsize=9.4,
                        weight="bold", ha="center", va="center", zorder=4)
            left += value
        ax.text(total + 22, y, f"{total:,}", color=INK, fontsize=9.5, weight="bold",
                ha="left", va="center", clip_on=False)

    legend_y = 0.333
    legend_items = [(0.071, OCHRE, "Shared seed"),
                    (0.225, PETROL, "Search / expansion"),
                    (0.406, RUST, "Link-first, graph only")]
    for x, color, label in legend_items:
        fig.add_artist(Rectangle((x, legend_y - 0.006), 0.012, 0.017,
                                 transform=fig.transFigure, facecolor=color, edgecolor="none"))
        fig.text(x + 0.018, legend_y, label, fontsize=8.5, color=INK, va="center")
    fig.text(0.071, 0.294,
             "Vector: 605 shared seeds + 1,125 passage search / expansion.",
             fontsize=8.6, color=MUTED, va="top")
    fig.text(0.071, 0.263,
             "Graph: 580 shared seeds + 732 node search / lookup + 81 link-first.",
             fontsize=8.6, color=MUTED, va="top")

    fig.text(0.555, 0.815, "B  Following links to original text", color=INK,
             fontsize=13.0, weight="bold", fontfamily="DejaVu Serif", va="top")
    fig.text(0.555, 0.777, "Graph episodes with a recorded link lookup", color=MUTED,
             fontsize=9.5, va="top")
    flow = fig.add_axes([0.548, 0.235, 0.405, 0.515], facecolor=PAPER)
    flow.set_axis_off()

    add_box(flow, 0.06, 0.78, 0.88, 0.15, PALE_OCHRE, OCHRE)
    flow.text(0.50, 0.855, "200 graph episodes", transform=flow.transAxes,
              ha="center", va="center", fontsize=11.2, weight="bold", color=INK)
    flow.text(0.50, 0.805, "one assigned question per episode", transform=flow.transAxes,
              ha="center", va="center", fontsize=8.8, color=MUTED)
    flow.annotate("", xy=(0.50, 0.69), xytext=(0.50, 0.77), xycoords="axes fraction",
                  arrowprops={"arrowstyle": "-|>", "color": MUTED, "lw": 1.1})

    add_box(flow, 0.06, 0.49, 0.88, 0.19, PALE_PETROL, PETROL)
    flow.text(0.50, 0.615, "41 episodes had a nonempty link call", transform=flow.transAxes,
              ha="center", va="center", fontsize=10.2, weight="bold", color=INK)
    flow.text(0.50, 0.545, "103 successful calls · 100 nonempty responses", transform=flow.transAxes,
              ha="center", va="center", fontsize=9.2, color=PETROL, weight="bold")
    flow.annotate("", xy=(0.50, 0.40), xytext=(0.50, 0.48), xycoords="axes fraction",
                  arrowprops={"arrowstyle": "-|>", "color": MUTED, "lw": 1.1})

    add_box(flow, 0.06, 0.19, 0.88, 0.21, PALE_RUST, RUST)
    flow.text(0.50, 0.345, "17 episodes opened a passage first listed by a link", transform=flow.transAxes,
              ha="center", va="center", fontsize=9.9, weight="bold", color=INK)
    flow.text(0.50, 0.285, "81 exposures: 1 citation-only · 58 endpoint-only", transform=flow.transAxes,
              ha="center", va="center", fontsize=8.9, color=RUST, weight="bold")
    flow.text(0.50, 0.235, "22 listed by both in the same response", transform=flow.transAxes,
              ha="center", va="center", fontsize=8.8, color=MUTED)

    flow.text(0.06, 0.115,
              "Separately: 4 episodes had a nonempty call on a node first seen as a link endpoint.",
              transform=flow.transAxes, ha="left", va="center", fontsize=8.3, color=INK)
    flow.text(0.06, 0.045,
              "All 103 link calls left the relation filter unset.",
              transform=flow.transAxes, ha="left", va="center", fontsize=8.5, color=RUST, weight="bold")

    fig.add_artist(plt.Line2D([0.055, 0.95], [0.155, 0.155], transform=fig.transFigure,
                              color=RULE, linewidth=0.9))
    fig.text(0.056, 0.118,
             "A passage counts once per episode after original text from it reaches a confirmed model input.",
             fontsize=8.8, color=INK, va="top")
    fig.text(0.056, 0.079,
             "The evidence audit independently checks whether the passages visible at a stop were sufficient.",
             fontsize=8.8, color=MUTED, va="top")

    png = OUT / "agentic-beam-source-routes.png"
    pdf = OUT / "agentic-beam-source-routes.pdf"
    fig.savefig(png, dpi=150, facecolor=PAPER, metadata={"Title": TITLE})
    fig.savefig(pdf, facecolor=PAPER, metadata={
        "Title": TITLE,
        "Subject": f"Verified source SHA-256 {SOURCE_SHA256}; evidence digest {EVIDENCE_SHA256}",
        "CreationDate": None,
        "ModDate": None,
    })
    plt.close(fig)
    return png, pdf


if __name__ == "__main__":
    for path in render():
        print(path.name, path.stat().st_size)
