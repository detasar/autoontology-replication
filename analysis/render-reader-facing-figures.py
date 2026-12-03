"""Render the study's reader-facing figures from their archived source records."""
import json
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "media" / "figures"
INK = "#172334"
MUTED = "#536172"
RULE = "#CCD0CD"
PAPER = "#FFFEFA"
FIELD = "#EFECE3"
PETROL = "#00665D"
MINT = "#DCEDE5"
OCHRE = "#805220"
SAND = "#F5E8CF"
RUST = "#A43F32"
ROSE = "#F7E5DD"

mpl.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "text.color": INK,
    "figure.facecolor": PAPER,
    "pdf.fonttype": 42,
})


def read(name):
    with (ROOT / "results" / name).open(encoding="utf-8") as file:
        return json.load(file)


def canvas(height):
    return plt.figure(figsize=(8.65, height))


def label(fig, x, y, value, *, size=10, color=INK, bold=False, align="left",
          serif=False, lines=1.28):
    return fig.text(x, y, value, ha=align, va="center", color=color, fontsize=size,
                    weight="bold" if bold else "normal",
                    family="DejaVu Serif" if serif else "DejaVu Sans",
                    linespacing=lines)


def rule(fig, x1, y1, x2, y2, *, color=RULE, width=.7, style="-"):
    fig.add_artist(plt.Line2D([x1, x2], [y1, y2], transform=fig.transFigure,
                              color=color, linewidth=width, linestyle=style,
                              solid_capstyle="butt", zorder=1))


def band(fig, x, y, width, height, face, edge="none"):
    fig.add_artist(Rectangle((x, y), width, height, transform=fig.transFigure,
                             facecolor=face, edgecolor=edge, linewidth=.7, zorder=0))


def arrow(fig, x1, y1, x2, y2, *, color=MUTED, turn=0, size=9):
    fig.add_artist(FancyArrowPatch(
        (x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=size,
        connectionstyle=f"arc3,rad={turn}", transform=fig.transFigure,
        color=color, linewidth=.9, shrinkA=0, shrinkB=0, zorder=2,
    ))


def panel(fig, letter, title, y, x=.045):
    label(fig, x, y, letter, size=10, color=PETROL, bold=True)
    label(fig, x + .036, y, title, size=12, serif=True, bold=True)


def save(fig, name, title):
    OUT.mkdir(exist_ok=True, parents=True)
    fig.savefig(OUT / f"{name}.pdf", metadata={
        "Title": title, "CreationDate": None, "ModDate": None,
    })
    fig.savefig(OUT / f"{name}.png", dpi=225, metadata={"Title": title})
    plt.close(fig)


def experimental_design():
    fig = canvas(4.85)
    label(fig, .041, .946, "Where the two workflows differ", size=19, serif=True, bold=True)
    label(fig, .041, .889, "Each question runs twice, with the same answering model within a pair.",
          color=MUTED, size=10.4)
    for x, name in ((.046, "Shared input"), (.346, "Comparison paths"), (.739, "Evaluation")):
        label(fig, x, .82, name, color=MUTED, bold=True, size=9.4)
    rule(fig, .045, .79, .955, .79)

    rows = (
        ("A", "Database questions", "BIRD · MultiSpider · TURSpider",
         "Question and\nSQLite database", "Physical schema and keys",
         "Schema + profiles, terms and joins", "Same SQL agent\nCompare executed rows",
         .689),
        ("B", "Fixed-reader memory", "BEAM · AMA-Bench",
         "Question and history\nInitial vector hit required", "Select passages by similarity",
         "Graph passages + similarity to fill", "Same reader and budget\nBlind answer grading",
         .453),
        ("C", "Agent-led memory", "200 BEAM questions",
         "Four shared, unopened\npassage candidates", "Repeat passage search",
         "Search nodes and follow links", "Grade answers, evidence\nand search effort",
         .217),
    )
    for letter, title, datasets, shared, control, treatment, outcome, y in rows:
        panel(fig, letter, title, y + .063)
        label(fig, .956, y + .063, datasets, color=MUTED, align="right", size=9.3)
        label(fig, .047, y - .037, shared, size=9.6)
        for center, note, face, color in ((y, control, SAND, OCHRE),
                                          (y - .075, treatment, MINT, PETROL)):
            band(fig, .345, center - .030, .315, .060, face)
            label(fig, .358, center, note, size=9.5, color=color, bold=True)
            rule(fig, .310, center, .325, center, color=MUTED)
            arrow(fig, .325, center, .338, center)
            rule(fig, .661, center, .694, center, color=MUTED)
        rule(fig, .278, y - .037, .310, y - .037, color=MUTED)
        rule(fig, .310, y - .075, .310, y, color=MUTED)
        rule(fig, .694, y - .075, .694, y, color=MUTED)
        arrow(fig, .694, y - .037, .730, y - .037)
        label(fig, .739, y - .037, outcome, size=9.8)
        if letter == "C":
            for center, color in ((y, OCHRE), (y - .075, PETROL)):
                arrow(fig, .650, center - .004, .618, center - .004, turn=-.70, size=6, color=color)
            label(fig, .345, .077, "Search continues until the agent answers or abstains.",
                  color=MUTED, size=8.9)
        else:
            rule(fig, .045, y - .133, .955, y - .133)
    save(fig, "study-paired-design", "Where the two workflows differ")


def bird_workflow_comparison():
    ours = read("bird/three-workflow-transitions.json")["accuracy_patterns"]["all_500"]
    assigned = sum(ours.values())
    counts = [sum(n for pattern, n in ours.items() if pattern[i] == "1") for i in range(3)]
    report = read("bird/nvidia-dev-workflow.json")
    base, enhanced = (report[key] for key in ("schema_only_correct", "ontology_workflow_correct"))
    external_n = report["scorable"]
    title = "What does each BIRD comparison measure?"
    fig = canvas(4.75)
    label(fig, .048, .944, title, size=19, serif=True, bold=True)
    label(fig, .048, .878, "Correct SQL results within each test set", color=MUTED, size=10.4)

    panel(fig, "A", "BIRD Mini-Dev · this study", .790)
    label(fig, .952, .790, f"{assigned:,} assigned questions", align="right", color=MUTED, size=9.6)
    for x, name, count, face, color in zip(
        (.048, .367, .686), ("One-call schema prompt", "Agent with raw catalog", "Same agent + ontology"),
        counts, (FIELD, SAND, MINT), (MUTED, OCHRE, PETROL),
    ):
        band(fig, x, .575, .266, .124, face)
        label(fig, x+.133, .661, f"{count:,} / {assigned:,}", align="center", size=16, color=color, serif=True, bold=True)
        label(fig, x+.133, .607, name, align="center", size=9.4)
    for x, left, right, color in (
        (.340, counts[0], counts[1], OCHRE),
        (.659, counts[1], counts[2], PETROL),
    ):
        label(fig, x, .725, f"{100 * (right-left) / assigned:+.1f} pp", align="center", color=color, size=9.6, bold=True)
        arrow(fig, x-.020, .641, x+.020, .641, color=color, size=8)
    label(fig, .048, .529, "The agent can inspect the database and test its SQL. Only its catalog varies in the second comparison.",
          size=9.8, color=MUTED)
    rule(fig, .048, .490, .952, .490)

    panel(fig, "B", "BIRD Dev · NVIDIA’s reported workflow", .433)
    label(fig, .952, .433, f"{external_n:,} scorable of {report['assigned']:,} assigned",
          align="right", color=MUTED, size=9.6)
    for x, count, name, face, color in (
        (.048, base, "Schema-only control", SAND, OCHRE),
        (.352, enhanced, "Ontology workflow", MINT, PETROL),
    ):
        band(fig, x, .223, .236, .125, face)
        label(fig, x+.118, .310, f"{count:,} / {external_n:,}", align="center",
              size=16, color=color, serif=True, bold=True)
        label(fig, x+.118, .255, name, align="center", size=9.5)
    label(fig, .318, .374, f"{100 * (enhanced-base) / external_n:+.1f} pp", align="center",
          color=PETROL, size=9.6, bold=True)
    arrow(fig, .290, .284, .344, .284, color=PETROL, size=8)
    label(fig, .615, .307, "The ontology arm also received", size=9.9, bold=True)
    count_examples = report["ontology_workflow_with_question_specific_examples"]
    count_hints = report["ontology_workflow_with_value_hints"]
    label(fig, .615, .250, f"Question-specific examples on {count_examples:,} assignments", color=MUTED, size=8.65)
    label(fig, .615, .200, f"Value hints on {count_hints:,} assignments", color=MUTED, size=8.65)
    rule(fig, .048, .141, .952, .141)
    label(fig, .048, .101, "pp = percentage points. The two panels use different benchmark splits and model configurations.",
          size=9, color=MUTED)
    label(fig, .048, .050, "NVIDIA’s BIRD Dev report: github.com/NVIDIA/auto-ontology-eval/pull/42",
          size=8.5, color=MUTED)
    save(fig, "bird-workflow-comparison", title)


def bird_repairs():
    bird = read("comparison/bird-beam.json")["bird"]
    cases = read("structure/paired-mechanism-witnesses.json")["bird"]
    c = bird["binary_transitions"]
    lost, recovered, same = c["1->0"], c["0->1"], c["0->0"] + c["1->1"]
    raw, compiled, total = c["1->1"] + lost, c["1->1"] + recovered, sum(c.values())
    assert total == bird["assigned"] and total == lost + recovered + same
    fig = canvas(5.15)
    label(fig, .047, .946, "Nine more correct queries", size=19, serif=True, bold=True)
    label(fig, .048, .892, "BIRD Mini-Dev · same SQL agent and databases; two catalogs",
          color=MUTED, size=10.2)
    panel(fig, "A", f"{same} of {total} questions kept the same outcome", .812)
    for n, x, w, color, side in ((lost, .48 - lost * .0093, lost * .0093, RUST, "lost"),
                                  (recovered, .48, recovered * .0093, PETROL, "recovered")):
        band(fig, x, .693, w, .054, color)
        label(fig, x + w / 2, .720, str(n), color="white", bold=True, align="center", size=10.4)
        label(fig, x + w / 2, .663, side, color=color, bold=True, align="center", size=9.2)
    rule(fig, .48, .681, .48, .758, color=INK, width=.8)
    label(fig, .049, .718, f"{raw}/{total}", color=OCHRE, size=16, serif=True, bold=True)
    label(fig, .049, .667, "raw catalog", color=MUTED, size=9.2)
    label(fig, .951, .718, f"{compiled}/{total}", color=PETROL, size=16,
          serif=True, bold=True, align="right")
    label(fig, .951, .667, "compiled catalog", color=MUTED, size=9.2, align="right")
    rule(fig, .047, .608, .952, .608)
    rule(fig, .5, .127, .5, .576)

    card = cases["BIRD:96:en"]
    before = card["raw"]["returned_distinct_card_names"]
    after = card["ontology"]["returned_distinct_card_names"]
    added = card["distinct_names_by_predicate_difference"]["flag_only"]
    assert before + added == after
    assert card["targeted_edit"]["edited_sql_sha256"] == card["ontology"]["sql_sha256"]
    panel(fig, "B", "Choose the field that names the fact", .557)
    label(fig, .047, .503, "Card Games · count names of cards with text boxes", color=MUTED, size=9.3)
    for y, desc, value, color, face in (
        (.410, "Use description text", before, OCHRE, SAND),
        (.288, "Use the Is Textless flag", after, PETROL, MINT),
    ):
        band(fig, .047, y - .040, .424, .081, face)
        label(fig, .060, y, desc, size=10, color=color, bold=True)
        label(fig, .456, y, f"{value:,}", align="right", color=color, bold=True, size=11.6)
    label(fig, .047, .193, f"{added} more distinct names, same frame filter", color=PETROL, size=9.5)
    label(fig, .047, .145, "The edited query matches the reference rows.", color=MUTED, size=9.0)

    ranks = cases["BIRD:225:en"]
    expected = ranks["reference_distinct_rows"]
    overlap = ranks["ontology"]["same_row_as_reference"]
    assert ranks["targeted_edit"]["edited_status"] == "correct"
    panel(fig, "C", "Reverse one ordering clause", .557, .532)
    label(fig, .532, .503, "Financial · rank age within gender", color=MUTED, size=9.3)
    for y, name, match, color, face in (
        (.431, "Submitted DESC", overlap, RUST, ROSE),
        (.309, "Youngest first (ASC)", expected, PETROL, MINT),
    ):
        label(fig, .532, y, name, size=9.7, bold=True)
        label(fig, .951, y, f"{match} of {expected} reference rows", align="right", color=color, size=9.4)
        bw = .415 / expected
        for offset in range(expected):
            band(fig, .533 + offset * bw, y - .060, bw * .75, .029,
                 color if offset < match else face)
    label(fig, .532, .193, "Each square represents one returned row.", color=MUTED, size=9.1)
    label(fig, .532, .145, "Dark fill marks a match to the reference.", color=MUTED, size=9.1)
    rule(fig, .047, .105, .952, .105)
    label(fig, .047, .062, "Both edits were executed on the original SQLite data. The historical catalog lookup is unknown.",
          color=MUTED, size=9.1)
    save(fig, "bird-paired-execution", "Nine more correct queries")


def beam_distribution():
    summary = read("beam/terra-full/summary.json")
    abilities = sorted(summary["by_ability"].items(), key=lambda row: row[1]["delta"])
    histories = list(summary["by_history"].values())
    total = summary["all_assigned"]
    assert all(value["n"] == 40 for _, value in abilities)
    assert all(history["n"] == 20 for history in histories)
    fig = canvas(4.9)
    label(fig, .048, .941, "Where the conversation-memory gain came from",
          size=18, serif=True, bold=True)
    label(fig, .049, .887, "BEAM · change in the mean rubric score when the same reader gets graph-assisted evidence",
          size=9.8, color=MUTED)
    panel(fig, "A", "By question ability", .807)
    panel(fig, "B", "By conversation", .807, .655)
    label(fig, .050, .755, "10 abilities · 40 questions each", color=MUTED, size=9.3)
    label(fig, .655, .755, "20 histories · 20 questions each", color=MUTED, size=9.3)

    a = fig.add_axes([.267, .222, .317, .495])
    b = fig.add_axes([.683, .222, .273, .495])
    for ax in (a, b):
        ax.set_xlim(-12, 30)
        ax.patch.set_alpha(0)
        ax.set_xticks([-10, 0, 10, 20, 30], ["−10", "0", "+10", "+20", "+30"])
        ax.tick_params(axis="x", labelsize=8.6, colors=MUTED, length=3)
        ax.set_yticks([])
        ax.spines[["left", "top", "right"]].set_visible(False)
        ax.spines["bottom"].set_color(RULE)
        ax.axvline(0, color=INK, linewidth=.85, zorder=2)
        ax.grid(axis="x", color=RULE, lw=.5, alpha=.68, zorder=0)
        ax.set_xlabel("Rubric points", color=MUTED, fontsize=9.1, labelpad=5)
    a.set_ylim(-.6, len(abilities) - .4)
    for y, (name, value) in enumerate(abilities):
        score = 100 * value["delta"]
        emphasized = name in {"temporal_reasoning", "knowledge_update"}
        color = PETROL if emphasized else (RUST if score < 0 else "#74878A")
        a.barh(y, score, height=.38, color=color, zorder=3)
        a.text(-12.6, y, name.replace("_", " ").capitalize(), transform=a.transData,
               color=PETROL if emphasized else INK, ha="right", va="center",
               weight="bold" if emphasized else "normal", fontsize=9.05)
    b.set_ylim(-1.0, len(histories))
    for i, score in enumerate(sorted(100 * row["delta"] for row in histories)):
        b.scatter(score, i, s=22, color=PETROL if score > 0 else RUST, zorder=3)
    mean = 100 * total["delta"]
    b.axvline(mean, color=PETROL, linewidth=1.1, linestyle=(0, (3, 3)), zorder=2)
    label(fig, .655, .119, f"Dashed line: all-question mean {mean:+.2f}", color=PETROL, size=9.4)
    selected = 100 * sum(value["delta"] for name, value in abilities
                         if name in {"temporal_reasoning", "knowledge_update"}) / len(abilities)
    label(fig, .049, .116, f"Dates and updates contribute {selected:.2f} of the {mean:.2f} points.",
          color=PETROL, size=9.6, bold=True)
    label(fig, .049, .070, "The grouping was chosen after scoring. Each dot at right is one complete conversation.",
          color=MUTED, size=9.0)
    save(fig, "beam-score-distribution", "Where the conversation-memory gain came from")


def beam_exposure():
    records = read("structure/figure-source-passages.json")["answer_cases"]
    evidence = read("structure/paired-mechanism-witnesses.json")["beam"]
    records = {record["id"]: record for record in records}
    examples = (
        ("gain-03", "A", "A second date makes the interval calculable", (
            (39, "User · Lunch on March 1"),
            (184, "Assistant · Webinar originally set for March 20"),
        ), ("No interval", "19 days"), .799),
        ("loss-03", "B", "A different example displaces the user's calculation", (
            (243, "User · First ace: 4/52"),
            (134, "Assistant · First ace: 4/52 in a tutorial"),
            (90, "Assistant · Red card or king: 7/13"),
        ), ("4/52", "7/13"), .415),
    )
    fig = canvas(5.9)
    label(fig, .047, .949, "What reached the reader?", size=19, serif=True, bold=True)
    label(fig, .048, .900, "BEAM · original-passage access in two saved pairs of answers", size=10.25, color=MUTED)
    for example_id, letter, title, passages, answers, y in examples:
        case, witnesses = records[example_id], evidence[example_id]
        rows = {item["index"]: item for item in case["passages"]}
        assert set(rows) == {n for n, _ in passages}
        panel(fig, letter, title, y)
        label(fig, .049, y - .047, case["question"], color=MUTED, size=9.45)
        for x, name, color in ((.678, "Vector alone", OCHRE), (.860, "Graph + vector", PETROL)):
            label(fig, x, y - .090, name, color=color, align="center", bold=True, size=9.6)
        for j, (number, desc) in enumerate(passages):
            py = y - .139 - j * .045
            row = rows[number]
            label(fig, .049, py, str(number), color=MUTED, size=8.8)
            label(fig, .104, py, desc, size=9.75)
            for x, mode, color, face in ((.678, "vector", OCHRE, SAND), (.860, "graph", PETROL, MINT)):
                seen = row["available"] in {"both", mode}
                assert seen == any(
                    witness["index"] == number and witness["role"] == row["role"]
                    for witness in witnesses[mode]["witnesses"]
                )
                band(fig, x - .060, py - .017, .120, .034, face if seen else PAPER,
                     "none" if seen else RULE)
                label(fig, x, py, "In input" if seen else "Out of input", align="center",
                      color=color if seen else MUTED, size=8.55, bold=seen)
        py = y - .147 - len(passages) * .045
        rule(fig, .049, py + .025, .952, py + .025)
        label(fig, .049, py, "Saved answer · whole-question rubric", size=9.3, bold=True)
        for x, answer, mode in zip((.678, .860), answers, ("vector", "graph"), strict=True):
            score = witnesses[f"{mode}_score"]
            label(fig, x, py, f"{answer} · {score:g}/1", align="center",
                  color=PETROL if score == 1 else RUST, size=10.0, bold=True)
    rule(fig, .048, .466, .952, .466)
    label(fig, .048, .049, "Passage text is paraphrased. Numbers identify original passages within each conversation.",
          color=MUTED, size=9.0)
    save(fig, "beam-evidence-displacement", "What reached the reader?")


def graph_citations():
    study = read("structure/edge-only-citation-example.json")
    replay = read("structure/agentic-beam-route-witness.json")["structural_replay"]
    extra, = study["edge_only"]
    assert replay["opened_edge_only_position"] == extra and replay["inference_calls"] == 0
    sources = {row["position"]: row for row in study["passages"]}
    assert sorted(sources) == study["indexed_path_packets"]
    fig = canvas(4.65)
    label(fig, .047, .943, "The deadline is cited by the link itself", size=19, serif=True, bold=True)
    label(fig, .049, .884, "BEAM · one relation in the frozen Auto Ontology graph", color=MUTED, size=10.2)
    panel(fig, "A", "What the graph stores", .798)
    for x, text in ((.05, study["source_object"]), (.706, study["target_object"])):
        band(fig, x, .660, .244, .075, MINT)
        label(fig, x + .122, .698, text, color=PETROL, bold=True, size=11.2, align="center")
    arrow(fig, .294, .698, .703, .698, color=PETROL)
    label(fig, .507, .737, study["plain_relation"], color=PETROL, size=9.5, align="center")
    for x, values in ((.172, study["source_packets"]), (.828, study["target_packets"])):
        rule(fig, x, .660, x, .609)
        label(fig, x, .580, "Cites " + ", ".join(map(str, values)), color=MUTED, size=9.6, align="center")
    rule(fig, .507, .698, .507, .578, color=RUST, style=(0, (2, 2)))
    band(fig, .297, .472, .422, .105, ROSE)
    label(fig, .508, .544, f"Cites passage {extra}", color=RUST, bold=True, align="center", size=10)
    label(fig, .508, .504, "The user says to submit by July 20.", color=INK, align="center", size=9.6)
    rule(fig, .048, .433, .952, .433)
    panel(fig, "B", "What each lookup can open on this route", .385)
    for y, title, desc, reaches in (
        (.296, "Native one-hop lookup", "Nominates the endpoint passages", False),
        (.203, "Scripted graph traversal", "Also opens the relationship citation", True),
    ):
        label(fig, .049, y, title, bold=True, size=10)
        label(fig, .367, y, desc, color=MUTED, size=9.5)
        face, text, color = (MINT, "Deadline reached", PETROL) if reaches else (FIELD, "Deadline absent", MUTED)
        band(fig, .744, y - .031, .207, .063, face)
        label(fig, .848, y, text, align="center", color=color, bold=True, size=9.55)
    label(fig, .049, .086, "This read-only replay ended before an agent answered. Other search paths may find the same date.",
          color=MUTED, size=9.0)
    save(fig, "beam-citation-routing", "The deadline is cited by the link itself")


def artifact_checks():
    census = read("bird/inferred-join-census.json")
    bad, = [item for item in census["same_entity_witness"]["matches"]
            if item["enabled_for_default_join_paths"]]
    report = read("structure/beam-edge-source-support.json")
    sample_size = report["sample_size"]
    direct = report["agreement"]["direct"]["both_supported"]["count"]
    wider = report["agreement"]["label_after_supplement"]["both_supported"]["count"]
    beam = read("structure/quality-shacl/beam.json")
    ama = read("structure/quality-shacl/ama.json")
    fig = canvas(4.7)
    label(fig, .047, .946, "A valid reference can point to the wrong thing",
          size=18.6, serif=True, bold=True)
    label(fig, .047, .885, "Separate checks on the frozen SQL catalog and memory graphs", size=10.25, color=MUTED)
    panel(fig, "A", "Does a suggested join preserve identity?", .809)
    label(fig, .048, .739, "A suggested equality in BIRD Card Games found paired rows for thousands of keys.", size=10.1)
    label(fig, .060, .646, f"{bad['join_rows']:,}", size=22, serif=True, bold=True, color=OCHRE)
    label(fig, .060, .589, "row pairs returned", size=9.7, color=MUTED)
    arrow(fig, .248, .643, .411, .643)
    label(fig, .450, .646, f"{bad['same_card_uuid_rows']:,}", size=22, serif=True, bold=True, color=RUST)
    label(fig, .450, .589, "same card UUID", size=9.7, color=MUTED)
    label(fig, .694, .637, "Declared UUID links establish\nwhich rows name the same card.", size=9.55, color=MUTED)
    rule(fig, .048, .532, .952, .532)
    panel(fig, "B", "Does an existing source support the graph's claim?", .477)
    for name, data, y in (("BEAM", beam, .382), ("AMA-Bench", ama, .322)):
        edge = data["profiles"]["stored_edge"]
        label(fig, .050, y, name, size=10.2, bold=True)
        label(fig, .226, y, f"{edge['conforming_focus_nodes']:,}/{edge['eligible_focus_nodes']:,} links",
              size=10.2, color=PETROL, bold=True)
        label(fig, .412, y, "have valid endpoints and source coordinates", size=9.8, color=MUTED)
    label(fig, .050, .236, "BEAM source sample", size=10.2, bold=True)
    label(fig, .298, .236, f"{direct}/{sample_size} fully supported by link citations", size=10.1, color=PETROL)
    label(fig, .298, .177, f"{wider}/{sample_size} with endpoint sources included", size=10.1, color=PETROL)
    label(fig, .049, .085, "The graph checks ask where a link points and whether the original passages entail its meaning.",
          size=9.0, color=MUTED)
    save(fig, "ontology-quality-checks", "A valid reference can point to the wrong thing")



def ontology_construction():
    profiles = read("structure/sql-catalog-profile.json")
    assert '"Is Textless"' in json.dumps(profiles) and '"isTextless"' in json.dumps(profiles)
    records = {edge["role"]: edge for edge in read("structure/figure-source-passages.json")["edges"]}
    assert [row["index"] for row in records["precedes"]["passages"]] == [216, 278]
    revision_sources = [row["index"] for row in records["supersedes"]["passages"]]
    assert revision_sources == [48, 251, 255, 272]

    fig = canvas(5.52)
    label(fig, .048, .951, "From raw records to searchable relationships", size=18, serif=True, bold=True)
    label(fig, .048, .902, "Two outputs of NVIDIA Auto Ontology, with original source examples", size=10.2, color=MUTED)
    panel(fig, "A", "A database field gets a semantic name", .828)
    for x, name in ((.049, "Physical schema"), (.376, "Compiled catalog"), (.698, "What the agent can look up")):
        label(fig, x, .767, name, size=9.7, bold=True, color=MUTED)
    band(fig, .047, .647, .259, .091, FIELD)
    label(fig, .062, .693, "cards.isTextless", size=10.65, bold=True)
    arrow(fig, .313, .693, .363, .693)
    band(fig, .375, .647, .269, .091, MINT)
    label(fig, .388, .693, "Card → Is Textless", size=10.65, color=PETROL, bold=True)
    arrow(fig, .650, .693, .688, .693)
    label(fig, .700, .693, "Column address and meaning\nExample stored value: 0", size=9.8)
    label(fig, .048, .605, "The original column and values stay in SQLite. The named term points back to them.",
          color=MUTED, size=9.2)
    rule(fig, .048, .561, .952, .561)

    panel(fig, "B", "Two synthetic BEAM histories yield source-citing links", .508)
    for y, start, end, relation, outcome, color, face in (
        (.398, "Pilates starts Apr 22\nUser · passage 216",
         "Summer camp starts Jun 15\nUser · passage 278", "precedes",
         "The dates establish this order.", PETROL, MINT),
        (.234, "45-minute writing block\nAssistant · passage 48",
         "Short breaks every hour\nAssistant · passages 251, 255, 272", "supersedes",
         "The cited passages give both sets of advice and leave replacement unsubstantiated.", RUST, ROSE),
    ):
        band(fig, .047, y - .046, .278, .092, FIELD)
        band(fig, .677, y - .046, .275, .092, FIELD)
        label(fig, .059, y, start, color=INK, size=9.3)
        label(fig, .690, y, end, color=INK, size=9.3)
        if relation == "precedes":
            arrow(fig, .333, y, .668, y, color=color)
        else:
            arrow(fig, .669, y, .334, y, color=color)
        label(fig, .501, y + .029, relation, align="center", color=color, bold=True, size=9.5)
        band(fig, .047, y - .100, .905, .039, face)
        label(fig, .058, y - .080, outcome, size=9.05, color=color)
    label(fig, .047, .075, "Links keep passage citations. Two independent model reviewers checked the original text.",
          color=MUTED, size=9.1)
    save(fig, "ontology-construction", "From raw records to searchable relationships")


def ama_test_evidence():
    cases = {case["id"]: case for case in read("ama/case-review-coordinates.json")["cases"]}
    ledger = {case["id"]: case for case in read("ama/terra-items.json")}
    config = (
        ("A", "A symbolic test prints its result", "What did the program print for x = ½?",
         "ama-0173:q09", (
             (101, "Formula\nimplementation", ("graph", "vector")),
             (258, "Invocation\nand warnings", ("vector",)),
             (259, "Printed\nexpression", ("graph",)),
         ), ("Abstained", r"$1-(1-2^{-a})^b$"), .780),
        ("B", "Another suite replaces the requested output", "How many cases passed in the delta test?",
         "ama-0171:q02", (
             (240, "Other suite's\noutput", ("graph",)),
             (264, "Delta test\ninvocation", ("vector",)),
             (266, "26 success\nmarks", ("vector",)),
         ), ("26 cases", "Abstained"), .411),
    )
    fig = canvas(5.25)
    label(fig, .045, .949, "Which test output reached the reader?", size=18.5, serif=True, bold=True)
    label(fig, .045, .891, "AMA-Bench · selected original software actions and output", color=MUTED, size=10.2)
    for letter, title, question, key, packets, answers, y in config:
        panel(fig, letter, title, y)
        label(fig, .046, y - .049, question, color=MUTED, size=9.55)
        observed = {witness["packet"]: tuple(witness["visible_to"]) for witness in cases[key]["source_witnesses"]}
        for number, _, routes in packets:
            assert observed[number] == routes
        for x, (number, desc, _) in zip((.378, .560, .739), packets, strict=True):
            label(fig, x, y - .106, desc, align="center", size=9.05, bold=True)
            label(fig, x, y - .151, f"Passage {number}", align="center", size=8.6, color=MUTED)
            rule(fig, x, y - .174, x, y - .261)
        label(fig, .923, y - .122, "Answer · grade", align="center", size=9.0, color=MUTED, bold=True)
        for py, mode, text, arm_color, answer in zip(
            (y - .199, y - .253), ("vector", "graph"), ("Vector alone", "Graph + vector"),
            (OCHRE, PETROL), answers, strict=True,
        ):
            label(fig, .048, py, text, color=arm_color, bold=True, size=9.9)
            rule(fig, .190, py, .825, py, color=RULE)
            for x, (_, _, routes) in zip((.378, .560, .739), packets, strict=True):
                if mode in routes:
                    # Filled endpoint marks text included in the recorded input.
                    label(fig, x, py, "●", align="center", size=10.0, color=arm_color)
                else:
                    label(fig, x, py, "○", align="center", size=10.0, color=MUTED)
            score = cases[key][f"{mode}_score"]
            assert score == ledger[key]["raw" if mode == "vector" else "graph"]
            band(fig, .833, py - .021, .133, .043, MINT if score else ROSE)
            label(fig, .899, py, f"{answer} · {score}/1", align="center",
                  size=9.0, bold=True, color=PETROL if score else RUST)
    rule(fig, .047, .464, .953, .464)
    label(fig, .047, .079, "● Passage seen    ○ Passage absent     ·     The delta excerpt ends before the process summary.",
          color=MUTED, size=8.9)
    save(fig, "ama-test-evidence", "Which test output reached the reader?")


def turkish_observation_units():
    cases = read("turspider/case-grain.json")["cases"]
    fig = canvas(5.2)
    label(fig, .047, .948, "An average is only as good as what it counts",
          size=18.6, serif=True, bold=True)
    label(fig, .047, .891, "TURSpider · row-level replays on the original databases", color=MUTED, size=10.2)
    configurations = (
        ("A", "Are we averaging injuries per ship or per incident?", "injury", (
            ("attacking_ship_groups", "ship totals"), ("incident_rows", "incident rows"),
        ), "injuries", .803),
        ("B", "Some dogs appear more than once after the join", "dog_treatment", (
            ("one_row_per_treated_dog", "treated dogs"), ("one_row_per_treatment", "treatment rows"),
        ), "years total", .458),
    )
    for letter, title, name, measures, units, y in configurations:
        panel(fig, letter, title, y)
        case = cases[name]
        for x, (probe, group), mode, title, color, face in zip(
            (.047, .514), measures, ("raw", "ontology"), ("Raw catalog", "Compiled catalog"),
            (OCHRE, PETROL), (SAND, MINT), strict=True,
        ):
            count, total, average = case["source_probes"][probe]["ordered_rows"][0]
            assert average == total / count == case["saved_scores"][mode]["output"]
            band(fig, x, y - .207, .438, .150, face)
            label(fig, x + .012, y - .086, title, size=9.5, color=color, bold=True)
            label(fig, x + .012, y - .137, f"{total:g} {units} ÷ {count} {group}", size=10.2, bold=True)
            label(fig, x + .425, y - .155, f"{average:.3f}", size=15.0, serif=True, color=color,
                  bold=True, align="right")
            label(fig, x + .012, y - .181, f"Reference · {case['reference']:.3f}",
                  color=MUTED, size=9.0)
    rule(fig, .048, .514, .952, .514)
    dog = cases["dog_treatment"]
    duplicate_ages = [(int(age), joined - unique) for age, unique, joined
                      in dog["source_probes"]["age_multiplicity"]["ordered_rows"] if joined > unique]
    fixed = dog["source_probes"]["deduplicate_treatment_keys"]["ordered_rows"][0][2]
    assert sum(count for _, count in duplicate_ages) == 6 and fixed == dog["reference"]
    label(fig, .049, .182, "Six repeated ages", size=9.6, bold=True)
    for x, (age, count) in zip((.279, .463, .653), duplicate_ages, strict=True):
        label(fig, x, .182, "● " * count, size=8.1, color=RUST)
        label(fig, x, .143, f"Age {age}", size=8.95, color=MUTED)
    label(fig, .049, .085, f"A replay counting each dog once returns {fixed:.3f} years, the reference average.",
          size=9.5, color=MUTED)
    save(fig, "turspider-observation-grain", "An average is only as good as what it counts")


def offsets_across_studies():
    paired = read("comparison/bird-beam.json")
    spanish = read("multispider/summary.json")["primary_assigned_spanish"]
    turkish = read("turspider/summary.json")
    software = read("ama/terra-conditional.json")["conditional_assigned"]

    def binary(label, n, outcomes):
        wins, losses = outcomes["0->1"], outcomes["1->0"]
        assert sum(outcomes.values()) == n
        return label, n, wins, losses, 100 * wins / n, 100 * losses / n

    rows = (
        binary("BIRD", paired["bird"]["assigned"], paired["bird"]["binary_transitions"]),
        binary("Spanish MultiSpider", spanish["comparison"]["n"], spanish["binary_transitions"]),
        binary("Turkish TURSpider", turkish["assigned"], turkish["assigned_transitions"]["primary"]),
        binary("AMA-Bench", software["n"], software["transition_counts_missing_as_zero"]),
    )
    beam = paired["beam"]
    directions = beam["direction_counts"]
    memory = ("BEAM", beam["assigned"], directions["higher"], directions["lower"],
              beam["higher_score_contribution_points"], -beam["lower_score_contribution_points"])
    fig = canvas(4.95)
    label(fig, .047, .951, "New successes and new failures", size=18.7, serif=True, bold=True)
    label(fig, .047, .897, "How gains and losses contribute to the mean score within each benchmark",
          color=MUTED, size=10.1)
    panel(fig, "A", "Correctness · percentage points", .813)
    label(fig, .486, .744, "Losses", align="right", color=RUST, bold=True, size=9.6)
    label(fig, .540, .744, "Gains", color=PETROL, bold=True, size=9.6)
    label(fig, .932, .744, "Net change", align="right", color=MUTED, bold=True, size=9.4)

    def plot(row, y):
        name, n, wins, losses, up, down = row
        mid, factor = .516, .023
        if name == "Spanish MultiSpider":
            band(fig, .047, y - .033, .907, .065, FIELD)
        band(fig, mid - down * factor, y - .014, down * factor, .028, RUST)
        band(fig, mid, y - .014, up * factor, .028, PETROL)
        label(fig, .050, y + .014, name, size=10.1, bold=True)
        label(fig, .050, y - .023, f"{n:,} questions · {wins} higher · {losses} lower", size=8.8, color=MUTED)
        label(fig, mid - down * factor - .013, y, f"−{down:.2f}", align="right", color=RUST, size=9.3)
        label(fig, mid + up * factor + .013, y, f"+{up:.2f}", color=PETROL, size=9.3)
        label(fig, .932, y, f"{up - down:+.2f}", align="right", size=11.4, bold=True)

    for y, row in zip((.670, .567, .464, .361), rows, strict=True):
        plot(row, y)
    rule(fig, .516, .333, .516, .712, color=INK)
    rule(fig, .047, .299, .953, .299)
    panel(fig, "B", "Conversational rubric · points out of 100", .254)
    plot(memory, .166)
    rule(fig, .516, .124, .516, .208, color=INK)
    label(fig, .047, .060, "Bars sum within-question changes divided by the full cohort. AMA-Bench includes completed graphs.",
          color=MUTED, size=9.0)
    save(fig, "gains-and-losses", "New successes and new failures")



def precedence_paths():
    census = read("structure/beam-date-reach.json")["pooled"]
    report = read("structure/beam-temporal-chain.json")
    total = census["distinct_date_forward_event_pairs"]
    direct = census["direct_forward_arrow"]
    via_link = census["forward_path_including_direct"] - direct
    missing = census["no_forward_path"]
    example = report["actual_adjacent_date_example"]
    changes = report["summaries"]["additional_alternative_rule_arrows"]
    assert missing == report["summaries"]["native_graph_missing_paths"]
    assert total == direct + via_link + missing == report["summaries"]["alternative_rule_reachable_pairs"]
    assert example["stored_events_on_earlier_date"] == 1 and example["stored_events_on_later_date"] == 2

    fig = canvas(4.85)
    label(fig, .047, .948, "An event can have a date and no path",
          size=18.5, serif=True, bold=True)
    label(fig, .047, .885, "BEAM · directed time-order links in 20 frozen graphs", size=10.4, color=MUTED)
    panel(fig, "A", f"{total:,} comparable event pairs", .803)
    label(fig, .048, .744, "Count links from the earlier event to the later one in each history.",
          size=9.8, color=MUTED)
    left = .048
    for value, name, face, color in (
        (direct, "Direct link", PETROL, "white"),
        (via_link, "Multi-link path", MINT, PETROL),
        (missing, "No forward path", ROSE, RUST),
    ):
        width = .904 * value / total
        band(fig, left, .626, width, .076, face)
        label(fig, left + width / 2, .664, f"{value:,}", align="center", size=12, color=color, bold=True)
        label(fig, left + width / 2, .588, name, align="center", size=9.3, color=MUTED)
        left += width
    rule(fig, .048, .537, .952, .537)
    panel(fig, "B", "A large-history rule links just one event on the next date", .478)
    label(fig, .048, .420, "April 5, 2024", color=MUTED, bold=True, size=9.7)
    label(fig, .690, .420, "April 6, 2024", color=MUTED, bold=True, size=9.7)
    earlier = example["paraphrased_events"]["earlier_event"]
    bridge = example["paraphrased_events"]["native_bridge_target"]
    other = example["paraphrased_events"]["other_event_on_later_date"]
    band(fig, .048, .256, .273, .075, FIELD)
    label(fig, .060, .294, earlier, size=9.7)
    band(fig, .679, .316, .272, .075, MINT)
    label(fig, .691, .353, bridge, size=9.5)
    band(fig, .679, .196, .272, .075, ROSE)
    label(fig, .691, .233, other, size=9.2)
    arrow(fig, .322, .294, .672, .353, color=PETROL, turn=-.05)
    label(fig, .500, .369, "Native link", color=PETROL, size=9.5, align="center", bold=True)
    rule(fig, .323, .292, .654, .238, color=RUST, style=(0, (3, 3)), width=1.0)
    arrow(fig, .652, .239, .672, .234, color=RUST)
    label(fig, .501, .216, "Added in replay", color=RUST, size=9.4, align="center", bold=True)
    label(fig, .049, .118, f"Adding {changes:,} rule arrows between adjacent date groups made all {total:,} pairs reachable.",
          size=9.6, bold=True)
    label(fig, .049, .067, "The replay measures graph connectivity. It ended before answer generation.",
          size=9.1, color=MUTED)
    save(fig, "beam-precedence-paths", "An event can have a date and no path")


def source_capacity():
    report = read("beam/source-capacity.json")
    nmax, cmax = report["limits"]["original_turns"], report["limits"]["rendered_characters"]
    rows = {case["case"]: case for case in report["observations"]}
    fig = canvas(4.62)
    label(fig, .048, .946, "Making room for the missing passage", size=18.7, serif=True, bold=True)
    label(fig, .048, .880, f"BEAM · reconstruct the same reader input under its limits of {nmax} turns and {cmax:,} characters",
          size=10.0, color=MUTED)
    for i, (letter, key, title) in enumerate((
        ("A", "gain-03", "Lunch date"), ("B", "loss-03", "User's calculation"), ("C", "loss-05", "Repair report"),
    )):
        case = rows[key]
        x = .117 + i * .291
        panel(fig, letter, title, .788, x - .012)
        ax = fig.add_axes([x, .286, .219, .430])
        ax.set(xlim=(8.62, 13.41), ylim=(12750, 17350), xticks=[9, 10, 11, 12, 13],
               yticks=[13000, 14000, 15000, 16000, 17000])
        ax.set_yticklabels(["13,000", "14,000", "15,000", "16,000", "17,000"] if not i else [])
        ax.tick_params(axis="both", colors=MUTED, labelsize=8.5, length=0)
        ax.spines[:].set_visible(False)
        ax.add_patch(Rectangle((8.62, 12750), nmax - 8.62, cmax - 12750, facecolor=MINT, edgecolor="none"))
        ax.axvline(nmax, color=PETROL, lw=.9, ls="--")
        ax.axhline(cmax, color=PETROL, lw=.9, ls="--")
        ax.grid(axis="y", color=RULE, linewidth=.55)
        observed, added, fitted = [
            (case[name]["original_turns"], case[name]["rendered_characters"])
            for name in ("observed", "add_only", "deterministic_example")
        ]
        for tip, tail, marker, tone in (
            (added, observed, "s", RUST if case["minimum_original_turns_removed"] else PETROL),
            (fitted, added, "D", PETROL),
        ):
            if tip != tail:
                ax.annotate("", tip, tail,
                            arrowprops={"arrowstyle": "->", "color": tone, "shrinkA": 5, "shrinkB": 6})
                ax.scatter(*tip, color=PAPER, edgecolor=tone, marker=marker, s=35, zorder=4)
        ax.scatter(*observed, color=INK, s=26, zorder=4)
        if case["minimum_original_turns_removed"]:
            legend = f"{case['valid_minimal_allocations']} possible one-turn swaps"
        else:
            legend = "Adding the passage fits"
        label(fig, x + .109, .231, legend, color=PETROL, align="center", size=8.9, bold=True)
        label(fig, x + .109, .190, f"{fitted[0]} turns, {fitted[1]:,} characters", align="center", color=MUTED, size=8.8)
    fig.text(.028, .505, "Characters in input", va="center", rotation=90, color=MUTED, fontsize=9.15)
    label(fig, .537, .151, "Original conversation turns", align="center", size=9.1, color=MUTED)
    label(fig, .047, .093, "●  Saved input     □  Add the passage     ◇  Replace one other turn     Shading meets both limits.",
          color=MUTED, size=9.0)
    label(fig, .047, .052, "These reconstructions held the other known witnesses in place and generated no new answers.",
          color=MUTED, size=8.8)
    save(fig, "beam-source-capacity", "Making room for the missing passage")


def software_cycle():
    report = read("structure/ama-relation-validation.json")["first_cycle_orientation"]
    cycle = report["cycle"]
    assert [row["target_latest_packet"] for row in cycle] == [191, 125, 249]
    assert [row["explicit_source_required"] for row in cycle] == [True, True, False]
    fig = canvas(4.1)
    label(fig, .048, .945, "Following refinements can lead back to the same claim",
          size=17.1, serif=True, bold=True)
    label(fig, .048, .872, "AMA-Bench · three actual linked observations in one software-work graph",
          size=10.0, color=MUTED)
    positions = ((.24, .635), (.76, .635), (.505, .295))
    for (x, y), node in zip(positions, cycle, strict=True):
        band(fig, x - .160, y - .060, .320, .120, FIELD)
        label(fig, x, y + .016, node["node_label"].capitalize(),
              align="center", bold=True, size=10.2)
        label(fig, x, y - .030, f"Last cited passage {node['latest_packet']}",
              align="center", color=MUTED, size=9.2)
    arrow(fig, .406, .635, .593, .635, color=RUST)
    arrow(fig, .735, .572, .590, .360, color=RUST)
    arrow(fig, .409, .360, .256, .569, color=MUTED)
    label(fig, .500, .677, "refines", align="center", color=RUST, bold=True, size=9.7)
    label(fig, .753, .477, "refines", color=RUST, bold=True, size=9.7)
    label(fig, .209, .477, "refines", color=MUTED, bold=True, size=9.7)
    label(fig, .047, .144, "Red arrows go backward in citation order and require a model-chosen direction.",
          size=9.25, color=RUST)
    label(fig, .047, .091, "The gray arrow also follows the library's fallback rule. The loop's effect on answers is unmeasured.",
          size=9.1, color=MUTED)
    save(fig, "ama-refinement-cycle", "Following refinements can lead back to the same claim")


def software_step_labels():
    record = read("ama/step-labels.json")["witness"]
    replay = read("ama/step-header-budget.json")
    scores = next(row for row in read("ama/terra-items.json") if row["id"] == record["question_id"])
    k = sum(arm["context_contains_requested_original_step"]["contexts"] for arm in replay["results"].values())
    fit = sum(arm["context_contains_requested_original_step"]["add_original_step_keep_source"]["fits"]
              for arm in replay["results"].values())
    assert k == fit
    assert record["recorded_answers"]["graph"]["first_output_label"] == record["rows"][1]["reader_source_label"]
    fig = canvas(4.53)
    label(fig, .049, .946, "One software event, two numbering systems", size=18.5, serif=True, bold=True)
    label(fig, .049, .877, "AMA-Bench · the question asks when a debug message first appeared in output",
          color=MUTED, size=10.0)
    for i, (row, explanation) in enumerate(zip(record["rows"], ("Adds the debug print", "Prints the debug message"), strict=True)):
        y = .730 - .133 * i
        band(fig, .049, y - .044, .259, .088, FIELD)
        label(fig, .060, y, f"Step {row['original_step']}\n{explanation}", size=9.4, bold=True)
        arrow(fig, .311, y, .365, y)
        band(fig, .375, y - .044, .205, .088, MINT)
        label(fig, .478, y, f"Source {row['reader_source_label']}", size=10.3, bold=True,
              color=PETROL, align="center")
        arrow(fig, .582, y, .642, y)
        label(fig, .657, y, f"In input for {row['shown_to'].replace('text', 'vector').lower()}",
              size=9.5, color=MUTED)
    rule(fig, .049, .490, .950, .490)
    label(fig, .049, .441, f"Saved answers · reference step {record['reference_step']}",
          size=10.3, bold=True)
    for i, (name, value, score, color) in enumerate((
        ("Vector alone", record["recorded_answers"]["raw"]["insertion_or_occurrence_label"], scores["raw"], OCHRE),
        ("Graph + vector", record["recorded_answers"]["graph"]["first_output_label"], scores["graph"], PETROL),
    )):
        x = .049 + .465 * i
        band(fig, x, .282, .434, .105, SAND if not i else MINT)
        label(fig, x+.011, .335, name, color=color, bold=True, size=9.8)
        label(fig, x + .415, .335, f"Source {value} · {score}/1", align="right", size=10.5, color=RUST)
    label(fig, .050, .208, "The graph-assisted answer identifies the first output by its displayed source number.",
          size=9.65, color=MUTED)
    label(fig, .050, .153, f"Adding original step labels fits in all {fit} inputs with a passage from the requested step.",
          size=9.55, bold=True)
    label(fig, .050, .088, "The label replay generated no new answers. The grades use the original display.",
          size=9.0, color=MUTED)
    save(fig, "ama-step-mapping", "One software event, two numbering systems")



def software_search_gate():
    replay = read("ama/retrieval-replay.json")["groups"]
    stopped = replay["shared_logged_runtime_error"]
    controls = replay["paired_success_control"]
    fig = canvas(4.40)
    label(fig, .048, .943, "A search gate stopped both software readers", size=18, serif=True, bold=True)
    label(fig, .048, .877, "AMA-Bench · offline retrieval replay, ending before answer generation",
          color=MUTED, size=10.4)

    labels = ((.049, "Lookup applied to the same history"),
              (.512, f"Original stops · {stopped['selected']} queries"),
              (.753, f"Controls · {controls['selected']} queries"))
    for x, name in labels:
        label(fig, x, .759, name, size=9.6, color=MUTED, bold=True)
    rule(fig, .048, .716, .952, .716)
    for i, (key, name, detail) in enumerate((
        ("native", "Native library lookup", "Rerun the library's initial search"),
        ("scoped_proxy", "Approximate SQL replay", "Rank with the existing approximate index"),
        ("materialized_exact", "Exact within-history ranking", "Select the history before ranking its passages"),
    )):
        y = .640 - .142 * i
        label(fig, .049, y+.024, name, size=10.5, bold=True)
        label(fig, .049, y-.030, detail, size=9.3, color=MUTED)
        for group, x in ((stopped, .515), (controls, .756)):
            visible = group["routes"][key].get("positive", 0)
            n = group["selected"]
            assert visible in (0, n)
            color, face = (PETROL, MINT) if visible else (RUST, ROSE)
            band(fig, x, y-.046, .194, .092, face)
            label(fig, x+.097, y, f"{visible}/{n} with a hit", size=10.1, color=color, align="center", bold=True)
    rule(fig, .048, .285, .952, .285)
    assert stopped["routes"]["materialized_exact"]["positive"] == stopped["selected"]
    label(fig, .049, .211, f"Exact search found 12 passages for each of the {stopped['selected']} stops.",
          size=10.3, color=PETROL, bold=True)
    label(fig, .049, .144, "Controls come from the same affected histories and had paired answers originally.",
          size=9.4, color=MUTED)
    label(fig, .049, .089, "The original answer scores use the recorded library lookup.",
          size=9.1, color=MUTED)
    save(fig, "ama-retrieval-paths", "A search gate stopped both software readers")

if __name__ == "__main__":
    experimental_design()
    bird_repairs()
    bird_workflow_comparison()
    beam_distribution()
    beam_exposure()
    graph_citations()
    artifact_checks()
    ontology_construction()
    ama_test_evidence()
    turkish_observation_units()
    offsets_across_studies()
    precedence_paths()
    source_capacity()
    software_cycle()
    software_step_labels()
    software_search_gate()
