"""Render publication figures from the paired results and frozen replay evidence."""
import argparse
import json
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np


INK = "#172334"
MUTED = "#536172"
LINE = "#CCD0CD"
GREY = "#EFECE3"
SLATE = "#805220"
TEAL = "#00665D"
TEAL_LIGHT = "#DCEDE5"
RUST = "#A43F32"
RUST_LIGHT = "#F7E5DD"

mpl.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "text.color": INK,
    "pdf.fonttype": 42,
})


def read(root, name):
    return json.loads((root / "results" / name).read_text())


def heading(title, subtitle, *, height):
    figure = plt.figure(figsize=(9.2, height), facecolor="#FFFEFA")
    figure.text(.040, .965, title, va="top", fontsize=20, fontweight="bold", family="DejaVu Serif")
    figure.text(.041, .903, subtitle, va="top", fontsize=10.6, color=MUTED)
    return figure


def panel_title(ax, letter, title):
    ax.text(0, 1.055, letter, transform=ax.transAxes, fontsize=12,
            fontweight="bold", color=TEAL, va="bottom")
    ax.text(.065, 1.055, title, transform=ax.transAxes, fontsize=12,
            fontweight="bold", va="bottom")


def line(figure, x1, y1, x2, y2):
    figure.add_artist(plt.Line2D([x1, x2], [y1, y2], linewidth=.8, color=LINE))


def export(figure, out, name, title):
    figure.savefig(out / f"{name}.pdf", metadata={"Title": title, "CreationDate": None})
    figure.savefig(out / f"{name}.png", dpi=190, metadata={"Title": title})
    plt.close(figure)


def forest_axis(figure, rectangle, extent, xlabel):
    axis = figure.add_axes(rectangle)
    axis.set_xlim(*extent)
    axis.set_yticks([])
    axis.axvline(0, color=SLATE, linewidth=1, linestyle=(0, (2, 3)), zorder=1)
    axis.spines[["left", "right", "top"]].set_visible(False)
    axis.spines["bottom"].set_color(LINE)
    axis.tick_params(axis="x", length=3, pad=4, labelsize=9, colors=MUTED)
    axis.set_xlabel(xlabel, labelpad=8, fontsize=10, color=MUTED)
    return axis


def outcome_window(axis, y, point, interval):
    low, high = interval
    axis.hlines(y, low, high, color=TEAL, linewidth=2)
    axis.vlines([low, high], y - .073, y + .073, color=TEAL, linewidth=1.1)
    axis.scatter([point], [y], color=TEAL, s=52, zorder=4, marker="D")
    lower = f"{low:+.2f}" if low else "0.00"
    label = f"{point:+.2f}  [{lower}, {high:+.2f}]".replace("-", "−")
    axis.annotate(label, (point, y), (0, 10), textcoords="offset points", ha="center",
                  fontsize=10, fontweight="bold", color=INK,
                  bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})


def study_effects_figure(root, out):
    comparison = read(root, "comparison/bird-beam.json")
    bird, beam = comparison["bird"], comparison["beam"]
    ama = read(root, "ama/terra-conditional.json")["conditional_assigned"]
    spanish = read(root, "multispider/summary.json")["primary_assigned_spanish"]
    turkish = read(root, "turspider/summary.json")
    es = spanish["comparison"]
    tr = turkish["primary_assigned"]["assigned_pair"]
    bird_pairs, es_pairs = bird["binary_transitions"], spanish["binary_transitions"]
    tr_pairs = turkish["assigned_transitions"]["primary"]
    assert sum(bird_pairs.values()) == bird["assigned"]
    assert sum(es_pairs.values()) == es["n"]
    assert sum(tr_pairs.values()) == tr["n"]

    title = "How much each benchmark changed"
    figure = heading(title, "The same questions in each pair · intervals resample complete databases or histories", height=8.05)
    figure.text(.041, .818, "A   Correctness on SQL and software-memory questions",
                fontsize=12.5, fontweight="bold")
    accuracy = forest_axis(figure, [.535, .340, .414, .425], (-6.2, 8.9),
                           "Difference in accuracy (percentage points)")
    accuracy.set(ylim=(-.45, 3.55), xticks=[-6, -4, -2, 0, 2, 4, 6, 8])

    accuracy_rows = [
        ("BIRD · SQL execution",
         f"{bird_pairs['1->1'] + bird_pairs['1->0']} → {bird_pairs['1->1'] + bird_pairs['0->1']} correct of {bird['assigned']}",
         f"Physical → compiled catalog · {bird['clusters']} databases",
         bird["difference_points"], bird["bootstrap_95_points"]),
        ("Spanish MultiSpider · SQL execution",
         f"{es_pairs['1->1'] + es_pairs['1->0']} → {es_pairs['1->1'] + es_pairs['0->1']} correct of {es['n']:,}",
         f"Physical → compiled catalog · {es['clusters']} databases",
         100 * es["delta"], [100 * value for value in es["bootstrap_95"]]),
        ("Turkish TURSpider · SQL execution",
         f"{tr_pairs['1->1'] + tr_pairs['1->0']} → {tr_pairs['1->1'] + tr_pairs['0->1']} correct of {tr['n']:,}",
         f"Physical → compiled catalog · {tr['clusters']} databases",
         100 * tr["delta"], [100 * value for value in tr["bootstrap_95"]]),
        ("AMA-Bench · software memory",
         f"{ama['correct']['raw']} → {ama['correct']['graph']} correct of {ama['n']}",
         f"Vector → graph priority + vector fill · {ama['clusters']} completed histories",
         100 * ama["delta"], [100 * value for value in ama["bootstrap_95"]]),
    ]
    for y, (label, scores, contrast, difference, interval) in zip((3, 2, 1, 0), accuracy_rows, strict=True):
        row = accuracy.get_position().y0 + accuracy.get_position().height * (y + .45) / 4
        figure.text(.041, row + .027, label, fontsize=11.8, fontweight="bold")
        figure.text(.041, row - .004, scores, fontsize=11.1)
        figure.text(.041, row - .031, contrast, fontsize=9.6, color=MUTED)
        outcome_window(accuracy, y, difference, interval)

    line(figure, .041, .252, .959, .252)
    figure.text(.041, .217, "B   Conversation-memory rubric", fontsize=12.5, fontweight="bold")
    figure.text(.041, .161, "BEAM · fixed reader", fontsize=11.8, fontweight="bold")
    figure.text(.041, .124, f"{beam['control_score']:.2f} → {beam['ontology_score']:.2f} points out of 100", fontsize=11.1)
    figure.text(.041, .092,
                f"Vector → graph priority + vector fill · {beam['assigned']} questions, {beam['clusters']} histories",
                fontsize=9.6, color=MUTED)
    rubric = forest_axis(figure, [.535, .098, .414, .105], (-2, 11.2),
                         "Difference in mean rubric points (0–100 scale)")
    rubric.set(ylim=(-.36, .81), xticks=[0, 2, 4, 6, 8, 10])
    outcome_window(rubric, 0, beam["difference_points"], beam["bootstrap_95_points"])

    figure.text(.041, .016, "Bars and brackets show 95% intervals from resampling whole databases or histories.",
                fontsize=9.25, color=MUTED)
    export(figure, out, "study-paired-effects", title)


def bird_resource_figure(root, out):
    receipts = read(root, "bird/receipt-summary.json")
    native = {stage["stage"]: stage for stage in receipts["stages"]}
    raw_stage, compiled_stage = native["a-raw"], native["a-ontology"]

    def usage(stage):
        model, = stage["model_usage"].values()
        return model

    raw, compiled, build = map(usage, (raw_stage, compiled_stage, native["ontology"]))
    title = "When fewer SQL calls use more tokens"
    figure = heading(title, "BIRD Mini-Dev · the same SQL agent on 500 questions per catalog",
                     height=5.95)

    work = figure.add_axes([.048, .542, .435, .245])
    work.set(xlim=(0, 1), ylim=(0, 1))
    work.axis("off")
    panel_title(work, "A", "Model workload")
    work.text(.0, .855, "Raw catalog", fontsize=10.2, color=MUTED)
    work.text(.985, .855, "Compiled catalog", ha="right", fontsize=10.2, color=TEAL)
    for y, label, left, right in (
        (.60, "Calls with usage", raw["calls_with_reported_usage"],
         compiled["calls_with_reported_usage"]),
        (.235, "Input tokens", raw["input_tokens"], compiled["input_tokens"]),
    ):
        step = .106 if right > left else -.106
        work.annotate("", (.622, y + step / 2), (.364, y - step / 2),
                      arrowprops={"arrowstyle": "->", "linewidth": 1.45, "color": TEAL})
        work.text(.005, y - step / 2, f"{left:,}", va="center", fontsize=11.7,
                  fontweight="bold")
        work.text(.985, y + step / 2, f"{right:,}", ha="right", va="center", fontsize=11.7,
                  fontweight="bold", color=TEAL)
        work.text(.494, y - .136, label, ha="center", va="center", fontsize=9.8, color=MUTED)

    timing = figure.add_axes([.577, .570, .359, .209])
    timing.set(xlim=(4, 33.8), ylim=(-.53, 1.48), yticks=[1, 0], yticklabels=["Median", "95th pct."])
    timing.tick_params(axis="y", length=0, labelsize=9.2, colors=MUTED, pad=5)
    timing.tick_params(axis="x", length=3, labelsize=9, colors=MUTED)
    timing.spines[["left", "right", "top"]].set_visible(False)
    timing.spines["bottom"].set_color(LINE)
    timing.set_xlabel("Successful episode time (seconds)", fontsize=9.8, color=MUTED)
    figure.text(.561, .813, "B", fontsize=12, color=TEAL, fontweight="bold")
    figure.text(.593, .813, "Median and 95th percentile", fontsize=12, fontweight="bold")
    for y, metric in [(1, "p50"), (0, "p95_nearest_rank")]:
        left = raw_stage["successful_item_seconds"][metric]
        right = compiled_stage["successful_item_seconds"][metric]
        timing.hlines(y, left, right, color=LINE, linewidth=1.9)
        timing.scatter([left, right], [y, y], c=[SLATE, TEAL], marker="o", s=36, zorder=3)
        for x, color, side in ((left, MUTED, -1), (right, TEAL, 1)):
            timing.annotate(f"{x:.2f}", (x, y), (5 * side, 8 * side),
                            textcoords="offset points", ha="center", va="center",
                            color=color, fontsize=9.0)

    line(figure, .041, .458, .959, .458)
    cost = figure.add_axes([.207, .181, .709, .186])
    figure.text(.041, .404, "C", fontsize=12, color=TEAL, fontweight="bold")
    figure.text(.073, .404, "Estimated model charges for this corpus", fontsize=12, fontweight="bold")
    raw_usd, compiled_usd, build_usd = [
        float(model["estimated_usd_excluding_unreported_cache_writes"])
        for model in (raw, compiled, build)
    ]
    cost.set(xlim=(0, 7.8), ylim=(-.49, 1.48), yticks=[1, 0],
             yticklabels=["Raw catalog", "Compiled catalog"], xticks=np.arange(8))
    cost.tick_params(axis="y", length=0, labelsize=10.3, colors=MUTED, pad=8)
    cost.tick_params(axis="x", length=3, labelsize=9, colors=MUTED)
    cost.spines[["left", "right", "top"]].set_visible(False)
    cost.spines["bottom"].set_color(LINE)
    cost.set_xlabel("Estimated USD", fontsize=9.8, color=MUTED)
    cost.barh([1, 0], [raw_usd, compiled_usd], height=.51, color=[SLATE, TEAL])
    cost.barh(0, build_usd, left=compiled_usd, height=.51, color=TEAL_LIGHT)
    for x, y, amount, label, color in (
        (raw_usd / 2, 1, raw_usd, "answers", "white"),
        (compiled_usd / 2, 0, compiled_usd, "answers", "white"),
        (compiled_usd + build_usd / 2, 0, build_usd, "build", INK),
    ):
        cost.text(x, y, f"${amount:.2f} {label}", ha="center", va="center",
                  fontsize=9.4, color=color, fontweight="bold")
    figure.text(.041, .074, "Both arms used five workers. Latency uses 497 successful raw episodes and 500 successful compiled episodes.",
                fontsize=9.1, color=MUTED)
    figure.text(.041, .044, "Charges apply historical prices to logged usage. One raw request had an unresolved charge.",
                fontsize=9.1, color=MUTED)
    export(figure, out, "bird-workload-tradeoff", title)


def sql_language_figure(root, out):
    audit = read(root, "structure/sql-language-inputs.json")["editions"]
    spanish, turkish = audit["es"], audit["tr"]
    assert "Song_Name" in spanish["example"]["table_and_column_names"]["singer"]
    assert "şarkı_ismi" in turkish["example"]["table_and_column_names"]["şarkıcı"]
    assert spanish["counts"]["databases"] == turkish["counts"]["databases"] == 20
    title = "The question language and the schema language"
    figure = heading(title, "Spanish MultiSpider and Turkish TURSpider · source audit across 20 SQLite databases per edition",
                     height=6.36)

    source = figure.add_axes([.047, .540, .906, .257])
    source.set(xlim=(0, 1), ylim=(0, 1))
    source.axis("off")
    panel_title(source, "A", "A song name has two physical addresses")
    source.text(.003, .817, "Registered question language", fontsize=9.5, color=MUTED)
    source.text(.659, .817, "Column in the stored database", fontsize=9.5, color=MUTED)
    for y, language, cue, code, color in (
        (.592, "Spanish MultiSpider", "Original Spider identifiers", "singer.Song_Name", MUTED),
        (.247, "Turkish TURSpider", "Localized identifiers", "şarkıcı.şarkı_ismi", TEAL),
    ):
        source.text(.003, y, language, va="center", fontweight="bold", fontsize=11.1, color=color)
        source.text(.003, y - .142, cue, va="center", fontsize=9.8, color=MUTED)
        source.annotate("", (.62, y), (.38, y),
                        arrowprops={"arrowstyle": "->", "color": color, "linewidth": 1.25})
        source.text(.66, y, code, fontfamily="DejaVu Sans Mono", fontsize=11.9,
                    va="center", fontweight="bold", color=color)
    line(figure, .041, .514, .959, .514)

    marks = figure.add_axes([.047, .155, .431, .273])
    marks.set(xlim=(0, 1), ylim=(0, 1))
    marks.axis("off")
    panel_title(marks, "B", "Names with Turkish-specific letters")
    slots = (
        (.766, "MultiSpider · tables", spanish["counts"], "tables", MUTED),
        (.568, "MultiSpider · columns", spanish["counts"], "columns", MUTED),
        (.355, "TURSpider · tables", turkish["counts"], "tables", TEAL),
        (.153, "TURSpider · columns", turkish["counts"], "columns", TEAL),
    )
    for y, label, counts, unit, color in slots:
        total = counts[unit]
        localized = counts[f"{unit}_with_local_letters"]
        marks.text(.004, y + .069, label, va="center", fontsize=10.0, color=color)
        marks.add_patch(Rectangle((.004, y - .024), .705, .054, facecolor=GREY, linewidth=0))
        marks.add_patch(Rectangle((.004, y - .024), .705 * localized / total, .054,
                                  facecolor=color, linewidth=0))
        marks.text(.984, y + .004, f"{localized}/{total}", va="center", ha="right",
                   fontsize=10.4, fontweight="bold", color=color)

    probes = figure.add_axes([.541, .155, .415, .273])
    probes.set(xlim=(0, 1), ylim=(0, 1))
    probes.axis("off")
    panel_title(probes, "C", "What SQLite actually resolves")
    probes.text(0, .89, "Table spelling in a LIMIT 0 query", fontsize=9.4, color=MUTED)
    values = (
        ("singer", spanish, "source_table_name"),
        ("SINGER", spanish, "uppercase_ASCII_name"),
        ("şarkıcı", turkish, "source_table_name"),
        ("ŞARKICI", turkish, "uppercase_local_name"),
        ("sarkici", turkish, "ASCII_simplification"),
    )
    for y, (code, edition, field) in zip(np.linspace(.73, .085, len(values)), values, strict=True):
        status = edition["example"]["name_resolution"][field]
        assert status in ("table resolved", "no such table")
        color = TEAL if status == "table resolved" else RUST
        probes.text(0, y, code, va="center", fontsize=10.4, fontfamily="DejaVu Sans Mono")
        probes.text(.995, y, status.capitalize(), ha="right", va="center",
                    color=color, fontsize=10.1, fontweight="bold")
        probes.hlines(y - .075, 0, 1, color=LINE, linewidth=.65)

    figure.text(.041, .087, "Bar length is the share of names containing the tested letters, such as ş, ı and ğ.",
                fontsize=9.3, color=MUTED)
    figure.text(.041, .054, "The naming examples come from the concert databases. The probes checked names with no row retrieval.",
                fontsize=9.3, color=MUTED)
    figure.text(.041, .023, "Inputs and name resolution are measured on the original SQLite files.",
                fontsize=9.3, color=MUTED)
    export(figure, out, "sql-language-context", title)


def multispider_bridge_figure(root, out):
    data = read(root, "structure/multispider-compiled-catalog.json")
    case = data["concert_example"]
    source_check = case["sqlite_replay"]
    raw, compiled = data["raw"], data["compiled"]
    assert raw["tables"] == compiled["tables"] == 80
    assert source_check["preserves_exact_bridge_pair_multiplicities"]
    assert case["physical_table_kept"] == "singer_in_concert"
    assert case["has_own_semantic_term"] is False
    field = case["physical_song_field_attributes"][0]
    relation = next(a for a in case["derived_sql_attributes"] if a["mentions_singer_bridge"])
    title = "How the catalog names the singer–concert join"
    figure = heading(title, "MultiSpider Spanish · native compilation of 20 SQLite schemas · concert database example",
                     height=6.65)

    source = figure.add_axes([.046, .561, .908, .250])
    source.set(xlim=(0, 1), ylim=(0, 1))
    source.axis("off")
    panel_title(source, "A", "The physical schema connects singers to concerts")
    source.text(0, .857, "The bridge table holds the key pair for each singer–concert link.",
                fontsize=10.2, color=MUTED)
    for x, width, name, fields, fill in (
        (0, .246, "singer", ("Singer_ID · primary key", "Song_Name · text"), "#F2F5F5"),
        (.365, .270, "singer_in_concert", ("Singer_ID · foreign key", "concert_ID · foreign key"), "#E9F4F0"),
        (.754, .246, "concert", ("concert_ID · primary key",), "#F2F5F5"),
    ):
        source.add_patch(Rectangle((x, .222), width, .514, facecolor=fill, edgecolor=LINE, lw=.8))
        source.text(x + .014, .627, name, fontsize=10.7, fontweight="bold",
                    fontfamily="DejaVu Sans Mono")
        for index, label in enumerate(fields):
            source.text(x + .014, .456 - .144 * index, label, fontsize=9.55, color=MUTED)
    for start, finish in (((.358, .456), (.252, .456)), ((.643, .312), (.747, .456))):
        source.annotate("", finish, start, arrowprops={
            "arrowstyle": "->", "color": TEAL, "linewidth": 1.32, "shrinkA": 0, "shrinkB": 0})
    source.text(.50, .092, f"{source_check['bridge_rows']} rows in the bridge", ha="center",
                color=TEAL, fontweight="bold", fontsize=10.1)
    line(figure, .041, .550, .959, .550)

    model = figure.add_axes([.046, .218, .908, .251])
    model.set(xlim=(0, 1), ylim=(0, 1))
    model.axis("off")
    panel_title(model, "B", "Compilation names a column and a relationship")
    model.text(.005, .572, relation["term"], fontsize=14.5, color=TEAL, fontweight="bold")
    model.text(.005, .431, "Catalog term for singer", fontsize=10.1, color=MUTED)
    for y, label, category, origin in (
        (.676, field["attribute"], "Column attribute", f"{field['table']}.{field['column']}"),
        (.270, relation["attribute"], "SQL attribute", "Joins the bridge to singer and concert"),
    ):
        model.annotate("", (.373, y), (.239, .546), arrowprops={
            "arrowstyle": "->", "color": TEAL, "linewidth": 1.28, "shrinkA": 0, "shrinkB": 0})
        model.text(.387, y, label, va="center", fontweight="bold", fontsize=11.8)
        model.text(.387, y - .136, category, va="center", fontsize=9.25, color=MUTED)
        model.text(.622, y, origin, va="center", fontsize=9.8, color=MUTED)
    line(figure, .041, .200, .959, .200)

    figure.text(.041, .150, f"The stored SQL preserves all {source_check['rows_in_stored_sql_attribute']} singer–concert pairs.",
                color=TEAL, fontweight="bold", fontsize=12.1)
    figure.text(.041, .107, "The comparison used the original SQLite file and matched identifiers and row multiplicities.",
                color=MUTED, fontsize=9.35)
    figure.text(.041, .064, f"Across all 20 databases, compilation adds {compiled['terms']} terms, {compiled['column_attributes']} column attributes and {compiled['sql_attributes']} SQL attributes.",
                color=MUTED, fontsize=9.35)
    figure.text(.041, .029, "This is a check of the compiled artifact. Benchmark scores come from the paired answer runs.",
                color=MUTED, fontsize=9.35)
    export(figure, out, "multispider-bridge", title)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    study_effects_figure(args.repository, args.destination)
    bird_resource_figure(args.repository, args.destination)
    sql_language_figure(args.repository, args.destination)
    multispider_bridge_figure(args.repository, args.destination)


if __name__ == "__main__":
    main()
