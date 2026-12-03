"""Render the frozen BEAM passage-coverage evidence as PNG and PDF."""
from pathlib import Path
import json
import runpy
import sys

from matplotlib.patches import Rectangle

stage=Path(sys.argv[1])
output=Path(sys.argv[2])
styling=runpy.run_path(str(stage/"analysis/render-study-mechanics.py"))
page=styling["page"]
text=styling["text"]
rule=styling["rule"]
section=styling["section"]
arrow=styling["arrow"]
PAPER="#F8F5ED"
INK="#18323A"
TEAL="#0C716B"
OCHRE="#B7832F"
RUST="#A84E36"
MUTED="#586B6D"
RULE="#D8D5CB"
PALE="#E9E3D4"
evidence=json.loads((stage/"results/structure/agentic-beam-source-coverage.json").read_bytes())
counts=evidence["totals_over_20_histories"]
roles=evidence["by_source_role"]
deadline=evidence["previously_replayed_deadline_passage"]
cited=counts["cited_by_node_or_link"]
indexed=counts["stored_passage_records"]
endpoint_only=counts["link_only_relative_to_its_endpoints_distinct_passages"]
only_links=counts["link_cited_without_any_node_citation"]
assert (indexed,cited,endpoint_only,only_links)==(12368,8144,192,10)

fig,ax=page(606)
fig.patch.set_facecolor(PAPER)
ax.set_facecolor(PAPER)
ax.text(34,32,"What share of indexed passages has a graph citation?",
        fontsize=16.7,color=INK,va="center",ha="left",fontweight="bold",fontfamily="DejaVu Serif")
text(ax,35,65,f"{100*cited/indexed:.1f}% · {cited:,} of {indexed:,} passage records · 20 histories",10.6,TEAL,True)
text(ax,35,82,"Read-only graph census · no answer retrieval, grading, or score change",9.5,RUST,True)
section(ax,"A",107,"Graph citations cover a larger share of user passages")
ax.add_patch(Rectangle((35,131),14,11,facecolor=TEAL,edgecolor="none"))
text(ax,56,136,"Cited by a node or link",9.6,MUTED)
ax.add_patch(Rectangle((261,131),14,11,facecolor=PALE,edgecolor="none"))
text(ax,282,136,"Indexed without a graph citation",9.6,MUTED)
text(ax,764,137,"Cited / indexed",9.5,MUTED,ha="right")
x0=225
width=408
for y,caption,given,total in [
    (175,"All passages",cited,indexed),
    (219,"User passages",roles["user"]["graph_cited"],roles["user"]["indexed"]),
    (263,"Assistant passages",roles["assistant"]["graph_cited"],roles["assistant"]["indexed"])
]:
    share=given/total
    ax.add_patch(Rectangle((x0,y-11),width,22,facecolor=PALE,edgecolor="none"))
    ax.add_patch(Rectangle((x0,y-11),width*share,22,facecolor=TEAL,edgecolor="none"))
    text(ax,35,y,caption,10.5,INK,True)
    text(ax,x0+width*share/2,y,f"{100*share:.1f}%",10,"white",True,ha="center")
    text(ax,764,y,f"{given:,} / {total:,}",10.2,INK,ha="right")

rule(ax,((x0,286),(x0+width,286)),RULE)
for tick in (0,25,50,75,100):
    x=x0+width*tick/100
    rule(ax,((x,285),(x,291)),MUTED,0.75)
    text(ax,x,301,f"{tick}%",9.1,MUTED,ha="center")
text(ax,35,330,"Vector search can rank every indexed passage in the current conversation.",9.8,MUTED)
text(ax,35,348,"In the registered extension, the graph can open an uncited passage if it is a shared candidate.",9.8,MUTED)

rule(ax,((35,371),(765,371)),RULE)
section(ax,"B",398,"Some passages are cited by a link and neither of its endpoints")
text(ax,35,431,f"{endpoint_only} passages",14.2,INK,True)
text(ax,35,454,"Each appears on a link whose",9.2,MUTED)
text(ax,35,471,"endpoints omit that passage",9.2,MUTED)
rule(ax,((232,448),(273,448)),MUTED,1.15)
rule(ax,((273,426),(273,480)),MUTED,1.15)
arrow(ax,(273,427),(303,427),MUTED,1.15)
arrow(ax,(273,479),(303,479),MUTED,1.15)
text(ax,322,427,f"{endpoint_only-only_links} also cited by another node",11,INK,True)
text(ax,322,479,f"{only_links} cited only by links within their history",11,TEAL,True)
text(ax,35,527,f"The July 20 deadline was opened through a link in a replay. {deadline['citing_nodes']} other nodes cite it.",9.5,MUTED)
text(ax,35,552,"Counts are passage records before search; one original turn can supply several. Reachability is not a scored answer.",9.1,RUST)
for ext in ("png","pdf"):
    name=output/f"beam-graph-source-coverage.{ext}"
    if ext=="pdf":
        fig.savefig(name,metadata={"ModDate":None,"CreationDate":None})
    else:
        fig.savefig(name,dpi=225)
    print(name.name,name.stat().st_size)

