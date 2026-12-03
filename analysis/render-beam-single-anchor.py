"""Plot original passages reachable from one node in the frozen BEAM graphs."""
import json
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "results/structure/agentic-beam-single-anchor-reach.json"
OUT = ROOT / "media/figures"
PAPER, INK, MUTED, TEAL, OCHRE, RUST, GRID = "#F8F5ED", "#18323A", "#586B6D", "#0C716B", "#B7832F", "#A84E36", "#D8D5CB"
mpl.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42})

def main():
    report = json.loads(RECORD.read_text(encoding="utf-8"))
    data = report["pooled_percent_of_graph_cited_passages_by_radius"]
    rows = (
        ("0","Starting node"),
        ("1","Within 1 link"),
        ("2","Within 2 links"),
        ("3","Within 3 links"),
        ("5","Within 5 links"),
        ("10","Within 10 links"),
        ("any_links","All reachable links"),
        ("any_links_and_source_lookup","All links and source lookup"),
    )
    totals = report["totals"]
    n_histories = len(report["history_counts"])
    assert all(0<=v["q1"]<=v["median"]<=v["q3"]<=100 for v in data.values())

    plt.rcParams.update({"pdf.fonttype":42})
    fig = plt.figure(figsize=(7.85,5.25), facecolor=PAPER)
    fig.text(.055,.939,"How far does one BEAM graph node reach?",
             fontsize=17.1,weight="bold",color=INK,va="center",fontfamily="DejaVu Serif")
    fig.text(.055,.886,"Median reach: 5.7% within two links; 85.0% through any stored link.",
             fontsize=10.2,color=TEAL,weight="bold",va="center")
    fig.text(.055,.849,f"Read-only structural replay · {totals['nodes']:,} starting nodes · {n_histories} histories · no answers scored",
             fontsize=8.9,color=RUST,va="center")
    fig.text(.055,.813,"Allowed exploration",fontsize=9.4,weight="bold",color=INK)
    fig.text(.946,.813,"Median",fontsize=9.4,weight="bold",color=INK,ha="right")

    ax = fig.add_axes([.355,.29,.492,.48],facecolor=PAPER)
    ax.set(xlim=(-2,100),ylim=(len(rows)-.6,-.5))
    ax.set_xticks(range(0,101,25),labels=["0", "25", "50", "75", "100"])
    ax.set_yticks([])
    ax.tick_params(axis="x",labelsize=9.0,length=0,pad=7,colors=MUTED)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.grid(axis="x",color=GRID,linewidth=.7)
    ax.set_axisbelow(True)
    for i,(key,label) in enumerate(rows):
        value = data[key]
        lower, middle, upper = value["q1"], value["median"], value["q3"]
        ax.plot([lower,upper],[i,i],color=OCHRE,linewidth=5.1,solid_capstyle="round",zorder=2)
        ax.plot(middle,i,"o",color=TEAL,markeredgecolor="white",markeredgewidth=.6,markersize=7,zorder=3)
        emphasis = i in (2,6,7)
        ax.text(-.61,i,label,transform=ax.get_yaxis_transform(),ha="left",va="center",
                fontsize=9.6,weight="bold" if emphasis else "normal",color=INK,clip_on=False)
        ax.text(1.20,i,f"{middle:.1f}%",transform=ax.get_yaxis_transform(),ha="right",va="center",
                fontsize=10.0,weight="bold" if emphasis else "normal",color=TEAL,clip_on=False)
    ax.set_xlabel("Share of original passages cited by the graph in each history (%)",
                  fontsize=9.4,color=INK,labelpad=10)
    legend = fig.add_axes([.604,.797,.16,.031])
    legend.set(xlim=(0,1),ylim=(0,1))
    legend.axis("off")
    legend.plot([.06,.31],[.5,.5],color=OCHRE,linewidth=4.0,solid_capstyle="round")
    legend.plot(.185,.5,"o",color=TEAL,markeredgecolor="white",markeredgewidth=.5,markersize=6)
    legend.text(.38,.5,"Middle 50%",color=MUTED,fontsize=8.6,va="center")
    fig.add_artist(plt.Line2D([.055,.946],[.169,.169],transform=fig.transFigure,color=GRID,lw=.85))
    fig.text(.055,.135,f"Each of the {totals['nodes']:,} nodes serves once as a starting point. Every route within the stated range is counted.",
             color=MUTED,fontsize=8.7)
    fig.text(.055,.101,f"The graph cites {totals['graph_cited_passages']:,} of {totals['indexed_passages']:,} original passages. Source lookup can find other nodes that cite a known passage.",
             color=MUTED,fontsize=8.7)
    fig.text(.055,.067,"Reachable source IDs are not necessarily opened, read, retrieved, or used in an answer.",
             color=RUST,fontsize=8.7)
    OUT.mkdir(parents=True,exist_ok=True)
    name = "One starting node reaches only part of a history"
    fig.savefig(OUT/"beam-single-anchor-reach.png",dpi=240,metadata={"Title":name})
    fig.savefig(OUT/"beam-single-anchor-reach.pdf",metadata={"Title":name,"CreationDate":None,"ModDate":None})
    plt.close(fig)

if __name__ == "__main__":
    main()

