"""Display the additive paired-score contributions of observed graph search groups."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

PAPER, INK, SOFT = "#FFFEFA", "#172E39", "#47616A"
GROUPS = (
    ("no_link_call_returned_a_relation", "No relationship\nreturned", "#28736A"),
    ("nonempty_link_call_without_opening_link_listed_text", "Relationship returned\nNo link-first passage opened", "#AA592F"),
    ("opened_link_listed_text", "Opened text first\nlisted by a link", "#28736A"),
)


def render(source, stem):
    groups = json.loads(source.read_text())["groups"]
    records = [groups[name] for name, _, _ in GROUPS]
    assert set(groups) == {name for name, _, _ in GROUPS}
    assert sum(r["pairs"] for r in records) == 200
    contribution = [100*r["contribution_to_all_200"] for r in records]
    assert abs(sum(contribution) - 4.820833333333333) < 1e-10
    plt.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42})
    fig = plt.figure(figsize=(10.9,5.75), facecolor=PAPER)
    fig.text(.067,.955,"Most of the gain occurred without a returned relationship",
             color=INK, fontsize=18, fontweight="bold", fontfamily="DejaVu Serif", va="top")
    fig.text(.069,.870,"Agent-led BEAM · 200 paired questions grouped by the graph agent’s recorded actions",
             color=SOFT, fontsize=10.4, va="top")
    ax=fig.add_axes((.115,.245,.805,.515),facecolor=PAPER)
    running=0.0
    ticks=[]
    for i,((_,label,color),row,value) in enumerate(zip(GROUPS,records,contribution,strict=True)):
        start, stop = running, running + value
        ax.bar(i,abs(value),bottom=min(start,stop),width=.54,color=color,zorder=3)
        ax.plot([i+.27,i+.73],[stop,stop],color=SOFT,lw=.8,ls="--",zorder=2)
        ax.text(i,(stop+.15) if value>0 else stop-.13,f"{value:+.2f}",ha="center",
                va="bottom" if value>0 else "top",color=INK,fontsize=12,weight="bold")
        ticks.append(f"{label}\n{row['pairs']} pairs")
        running=stop
    ax.bar(3,running,width=.59,color="#223C49",zorder=3)
    ax.text(3,running+.15,f"{running:+.2f}",ha="center",va="bottom",fontsize=12,weight="bold",color=INK)
    ticks.append("Overall gain\n200 pairs")
    ax.set_xticks(range(4),ticks,color=INK,fontsize=9.8)
    ax.set_ylim(0,6.1)
    ax.set_xlim(-.66,3.66)
    ax.yaxis.set_major_locator(MultipleLocator(1))
    ax.set_ylabel("Contribution to the overall mean\n(rubric points out of 100)",color=SOFT,fontsize=9.2)
    ax.grid(axis="y",color="#DDE4DE",lw=.8,zorder=0)
    ax.tick_params(axis="both",length=0,pad=7,labelcolor=INK)
    for edge in ("top","right","left"):
        ax.spines[edge].set_visible(False)
    ax.spines["bottom"].set_color("#CED6D1")
    fig.text(.116,.101,"Each group’s contribution is its total paired score difference divided by all 200 questions.",
             color=SOFT,fontsize=9.15)
    fig.text(.116,.059,"Groups reflect choices made during the search. Link-first means that a link call first listed a passage the agent later opened.",
             color=SOFT,fontsize=8.9)
    fig.savefig(stem.with_suffix(".pdf"),metadata={"CreationDate":None,"ModDate":None})
    fig.savefig(stem.with_suffix(".png"),dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data",type=Path)
    cli.add_argument("output_stem",type=Path)
    args=cli.parse_args()
    render(args.data,args.output_stem)
