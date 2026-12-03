"""Draw source-route bounds and one complete BEAM evidence trace."""

import json
from pathlib import Path
import runpy
import sys

root = Path(sys.argv[1])
output = Path(sys.argv[2])
style = runpy.run_path(str(root / "analysis/render-study-mechanics.py"))
page, label, rule, section = (style[key] for key in ("page", "text", "rule", "section"))
PAPER, ink, teal, ochre, rust = "#F8F5ED", "#18323A", "#0C716B", "#B7832F", "#A84E36"
muted, grid = "#586B6D", "#D8D5CB"

from matplotlib.patches import Rectangle

structure = root / "results" / "structure"
data = json.loads((structure / "beam-fixed-reader-source-routes.json").read_bytes())
counts = data["observed_generated_contexts"]["graph_assisted"]
case_data = json.loads((structure / "beam-case-witness-citations.json").read_bytes())["cases"]["gain-03"]
packets = {row["packet_index"]: row for row in case_data["witnesses"]}
lunch = packets[39]
webinar = packets[184]
assert (lunch["citing_nodes"], lunch["citing_links"]) == (7, 10)
assert (webinar["citing_nodes"], webinar["citing_links"]) == (0, 0)
assert webinar["selected_by_fixed_vector_reader"] and webinar["selected_by_fixed_graph_assisted_reader"]
assert (case_data["vector_score"], case_data["graph_assisted_score"]) == (0, 1)

total = counts["packets"]
cited = counts["node_cited"]
vector_only = counts["packets_without_node_citation"]
contexts = counts["reader_contexts"]
contexts_with_vector = counts["contexts_with_packet_without_node_citation"]
assert cited + vector_only == total

fig, ax = page(518)
fig.patch.set_facecolor(PAPER)
ax.set_facecolor(PAPER)
ax.text(34, 33, "Graph-assisted inputs still used vector search",
        fontsize=16.8, color=ink, va="center", ha="left", fontweight="bold",
        fontfamily="DejaVu Serif")
label(ax, 35, 67, f"Yes · {vector_only:,} of {total:,} passage appearances needed vector fill.", 11.0, teal, True)
label(ax, 35, 87, f"BEAM fixed reader · {contexts} generated answers · two panels show saved inputs and one scored pair", 9.4, muted)

section(ax, "A", 111, "Saved-input census · descriptive, not a rescore")
label(ax, 35, 141, f"{total:,} passage appearances across {contexts} answers", 10.1, muted)
bar_width = 730
node_width = bar_width * cited / total
ax.add_patch(Rectangle((35, 160), node_width, 32, facecolor="#D2E8E5", edgecolor="none"))
ax.add_patch(Rectangle((35 + node_width, 160), bar_width - node_width, 32,
                       facecolor=ink, edgecolor="none"))
label(ax, 35 + node_width / 2, 176, f"{cited:,}  ·  {100 * cited / total:.1f}%", 11.0, teal, True, "center")
label(ax, 35 + (bar_width + node_width) / 2, 176,
      f"{vector_only:,}  ·  {100 * vector_only / total:.1f}%", 10.8, "white", True, "center")
label(ax, 35, 211, "Node citation present", 10.6, teal, True)
label(ax, 35, 230, "These passages could arrive through either route.", 9.6, muted)
label(ax, 765, 211, "Vector fill required", 10.6, ink, True, "right")
label(ax, 765, 230, f"Seen in {contexts_with_vector} of {contexts} inputs.", 9.6, muted, ha="right")

rule(ax, ((35, 255), (765, 255)), grid)
section(ax, "B", 284, "One scored example: both dates were needed")
label(ax, 35, 317, "March 1", 13.5, ink, True)
label(ax, 420, 317, "March 20", 13.5, ink, True)
label(ax, 35, 341, "User recalls lunch  ·  passage 39", 10.1, ink)
label(ax, 420, 341, "Original webinar date  ·  passage 184", 10.1, ink)
label(ax, 35, 361, f"{lunch['citing_nodes']} citing nodes  ·  {lunch['citing_links']} citing links", 9.5, muted)
label(ax, 420, 361, "No graph citations  ·  vector fill", 9.5, muted)
label(ax, 35, 381, "Reached the graph-assisted reader only.", 9.5, muted)
label(ax, 420, 381, "Reached both readers.", 9.5, muted)
rule(ax, ((390, 310), (390, 392)), grid)
rule(ax, ((35, 405), (765, 405)), grid)
label(ax, 35, 426, "Vector  ·  March 20 only", 10.2, muted, True)
label(ax, 420, 426, "Graph-assisted  ·  March 1 and March 20", 10.2, teal, True)
label(ax, 35, 451, f"Withheld the interval  ·  {case_data['vector_score']:g}/1", 10.0, muted)
label(ax, 420, 451, f"Answered 19 days  ·  {case_data['graph_assisted_score']:g}/1", 10.0, teal)
label(ax, 35, 490, "Passage appearances are counted once per input. The 0/1 values are original rubric scores, not replayed grades.", 9.1, rust)

fig.savefig(output / "beam-hybrid-evidence.png", dpi=225)
fig.savefig(output / "beam-hybrid-evidence.pdf", metadata={"CreationDate": None, "ModDate": None})
