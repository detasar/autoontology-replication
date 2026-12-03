"""Render study designs and Turkish SQL checks from frozen evidence."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "media/figures"
INK, TEAL, MUTED = "#172334", "#00665D", "#536172"
RULE, RUST = "#CCD0CD", "#A43F32"
matplotlib.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42,
                            "figure.facecolor": "#FFFEFA", "axes.facecolor": "#FFFEFA"})


def page(h):
    fig = plt.figure(figsize=(8, h / 100))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 800), ylim=(h, 0), aspect="equal")
    ax.axis("off")
    return fig, ax


def text(ax, x, y, words, size=10.2, color=INK, bold=False, ha="left"):
    family = "DejaVu Serif" if size >= 17 else "DejaVu Sans"
    ax.text(x, y, words, va="center", ha=ha, color=color, fontsize=size, family=family,
            fontweight="bold" if bold else "normal", linespacing=1.22)


def rule(ax, vertices, color=RULE, width=1, dashed=False):
    xs, ys = zip(*vertices)
    ax.plot(xs, ys, color=color, lw=width, ls=(0, (3, 3)) if dashed else "-",
            solid_capstyle="butt", zorder=1)


def arrow(ax, tail, tip, color=MUTED, width=1.4):
    ax.add_patch(FancyArrowPatch(tail, tip, arrowstyle="-|>", mutation_scale=10,
                                 color=color, linewidth=width, shrinkA=0, shrinkB=0, zorder=2))


def elbow(ax, points, color=MUTED, width=1.4):
    rule(ax, points[:-1], color, width)
    arrow(ax, points[-2], points[-1], color, width)


def section(ax, letter, y, title):
    text(ax, 35, y, letter, 11.6, TEAL, True)
    text(ax, 62, y, title, 12, INK, True)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / (name + ".png"), dpi=225)
    fig.savefig(OUT / (name + ".pdf"), metadata={"ModDate": None, "CreationDate": None})
    plt.close(fig)


def decision_loop(ax, offset, title, tone, operations):
    """Each operation returns to the same decision, which has a separate stop exit."""
    x = offset
    text(ax, x + 163, 211, title, 12.0, tone, True, "center")
    rail = x + 332
    hub = x + 11
    rows = (288, 352, 416)
    rule(ax, [(rail, rows[-1]), (rail, 245), (hub, 245), (hub, 328)], MUTED, 1.1)
    arrow(ax, (hub, 328), (hub, 337), MUTED, 1.1)
    # Place the return-flow label over the top rail with whitespace on both sides.
    ax.add_patch(Rectangle((x + 83, 234), 173, 22, color="white", lw=0, zorder=1.5))
    text(ax, x + 170, 245, "Return retrieved page", 9.4, MUTED, ha="center")
    mid = rows[1]
    elbow(ax, [(x - 12, 174), (x - 12, mid), (hub - 12, mid)], MUTED, .95)
    ax.add_patch(Polygon([(hub, mid - 12), (hub + 11, mid), (hub, mid + 12), (hub - 11, mid)],
                         closed=True, facecolor="white", edgecolor=tone, lw=1.5, zorder=3))
    rule(ax, [(hub + 11, mid), (x + 39, mid)], tone, 1.1)
    rule(ax, [(x + 39, rows[0]), (x + 39, rows[-1])], tone, 1.1)
    for y, (action, detail) in zip(rows, operations, strict=True):
        arrow(ax, (x + 39, y), (x + 66, y), tone, 1.1)
        text(ax, x + 75, y - 7, action, 9.9, INK, True)
        text(ax, x + 75, y + 14, detail, 9.0, MUTED)
        rule(ax, [(x + 294, y), (rail, y)], MUTED, 1.1)
    elbow(ax, [(hub, mid + 14), (hub, 470), (x + 69, 470)], tone, 1.2)
    text(ax, x + 79, 470, "Choose to stop", 10.3, tone, True)


def agentic_design():
    cohort = json.loads((ROOT / "research/agentic-beam-cohort.json").read_text())
    decision = json.loads((ROOT / "research/agentic-beam-decision-amendment.json").read_text())
    count = len(cohort["questions"])
    audit_n = len(cohort["stop_audit_ids"])
    assert set(cohort["stop_audit_ids"]) <= {r["id"] for r in cohort["questions"]}
    assert decision["registered_invariants"]["episodes"] == 2 * count
    assert decision["registered_invariants"]["common_seed_candidates"] == 4
    assert decision["decision_model"] == "gpt-6.1-terra"
    assert decision["reasoning_effort"] == "low"
    fig, ax = page(702)
    text(ax, 34, 37, "Workflow for agent-led BEAM search", 19, INK, True)
    text(ax, 35, 73, f"Registered protocol · {count} paired questions · Same model and source limits",
         10.1, MUTED)
    for i in range(4):
        ax.add_patch(Rectangle((39 + 6 * i, 103 + 6 * i), 41, 15, lw=1.1, edgecolor=MUTED,
                               facecolor="white", zorder=2))
    text(ax, 119, 112, "Start from four identical passage candidates", 11.5, INK, True)
    text(ax, 119, 139, "Exact cosine ranking within the history. Each candidate initially shows metadata.",
         10.0, MUTED)
    rule(ax, [(400, 154), (400, 174), (24, 174)], MUTED, .95)
    rule(ax, [(400, 174), (419, 174)], MUTED, .95)
    decision_loop(ax, 36, "Iterative vector search", MUTED, (
        ("Reformulate the query", "Rank passages by similarity"),
        ("Expand a found passage", "Rank against its stored vector"),
        ("Open original passage", "Read role, time and text"),
    ))
    decision_loop(ax, 431, "Directed graph traversal", TEAL, (
        ("Find a graph anchor", "Node vectors or source lookup"),
        ("Follow a native link", "Choose relation or direction"),
        ("Open original passage", "Use a seed or graph citation"),
    ))
    text(ax, 35, 506, "Both agents can answer with original passage IDs or abstain for insufficient evidence.", 11.0, INK, True)
    text(ax, 35, 536, "The model chooses when to stop. The protocol sets no fixed decision count.", 10.1, MUTED)
    rule(ax, [(35, 563), (765, 563)])
    rule(ax, [(400, 585), (400, 679)])
    text(ax, 35, 594, "Operational interruption", 11.0, RUST, True)
    text(ax, 35, 626, "Errors, capacity limits or interruptions", 9.6, MUTED)
    text(ax, 35, 649, "can leave a run without a final answer.", 9.6, MUTED)
    text(ax, 424, 594, f"Blinded stop audit  ·  {audit_n} paired questions", 11.0, INK, True)
    text(ax, 424, 621, "Two questions per conversation history.", 9.6, MUTED)
    text(ax, 424, 643, f"Both arms give {2 * audit_n} traces of opened pages.", 9.6, MUTED)
    text(ax, 424, 665, "Arm, stop decision and score are hidden.", 9.6, MUTED)
    save(fig, "agentic-search-design")


def transcript_validation():
    audit = json.loads((ROOT / "results/structure/turspider-compiled-catalog-audit.json").read_text())
    witness = audit["independent_bridge_validation"]
    validator = witness["validator"]
    lookup = witness["react_retrieval"]
    submission = witness["react_submission"]
    retry = witness["sqlite_execution"]["minimal_wildcard_repair"]
    original, repaired, exhausted = submission["controls"]
    assert validator["validate_sql_attribute_returned_valid"]
    assert not validator["source_sqlite_execution_in_validator"]
    assert lookup["original_sql_visible_verbatim"]
    assert not original["submitted"] and original["additional_sql_runs"] == 1
    assert witness["sqlite_execution"]["original"]["error"] in original["message"]
    assert exhausted["submitted_exact_text"] and exhausted["additional_sql_runs"] == 0
    assert repaired["submitted_exact_text"] and repaired["additional_sql_runs"] == 1

    fig, ax = page(518)
    text(ax, 35, 40, "A saved query passed validation and failed in SQLite", 17.9, INK, True)
    text(ax, 35, 73, f"TURSpider  /  Read-only replay of {witness['stored_definition']['name']}", 10.1, MUTED)

    section(ax, "A", 124, "The catalog resolves the joins and retains its generated SQL")
    ax.add_patch(Rectangle((35, 151), 730, 91, facecolor="#F1F6F6", edgecolor="none", zorder=0))
    text(ax, 52, 174, "Catalog validation", 10.7, INK, True)
    text(ax, 52, 201, f"{validator['tables']} tables and {validator['joins']} joins resolve.", 9.5, MUTED)
    text(ax, 52, 222, "The check uses the catalog schema.", 9.5, MUTED)
    arrow(ax, (327, 198), (375, 198), TEAL)
    text(ax, 392, 174, "Named lookup shows the saved expression", 10.7, INK, True)
    sample = audit["stored_bridge_native_replays"][1]["expression"].split(", ")[0].removeprefix("SELECT ")
    ax.text(392, 201, sample, va="center", family="DejaVu Sans Mono", fontsize=9.4, color=INK)
    text(ax, 392, 222, "One of three projections with this syntax.", 9.5, MUTED)

    section(ax, "B", 290, "Submission depends on the query and remaining execution attempts")
    controls = (
        (35, "Saved SQL", "An execution is available", 'Syntax error near "*"', "SQLite rejects the query.", RUST),
        (279, "Same saved SQL", f"All {submission['registered_sql_cap']} executions used", "Accepted unrun", "No SQLite execution occurs.", MUTED),
        (523, "Edit only the projections", "Remove the three main. prefixes",
         f"{retry['rows']} rows × {retry['columns']} columns", "The two joins stay intact.", TEAL),
    )
    for x, name, condition, result, detail, color in controls:
        rule(ax, [(x, 322), (x + 226, 322)], color, 2.0)
        text(ax, x, 350, name, 10.7, INK, True)
        text(ax, x, 375, condition, 9.0, MUTED)
        text(ax, x, 414, result, 11.6, color, True)
        text(ax, x, 438, detail, 9.0, MUTED)

    rule(ax, [(35, 466), (765, 466)])
    text(ax, 35, 490, "The replay supplies the saved definition and tests the SQLite result.", 9.2, MUTED)
    save(fig, "turspider-transcript-validation")


def concert_key_paths():
    structure = ROOT / "results/structure"
    audit = json.loads((structure / "turspider-compiled-catalog-audit.json").read_text())
    witness = audit["same_column_declaration_native_fallback"]
    raw, compiled = (witness["arms"][arm] for arm in ("raw", "compiled"))
    concert, singer = compiled["persisted_links"]
    bridge = json.loads((structure / "multilingual-key-endpoint-audit.json").read_text())
    source = bridge["concert_typed_source_key_replay"]
    assert raw["self_guard_replay"]["source_equals_declared_target_by_column_id"]
    assert raw["self_guard_replay"]["created_edges_returned"] == 0
    assert concert["semantic_target_column"] is None and singer["default_enabled"]
    assert source["typed_pair_multisets_match"]
    rows = source["tr"]["nb_replayed_matches"]
    target = ".".join(raw["context_declared_FK_targets"][singer["field"]])

    fig, ax = page(518)
    text(ax, 35, 40, "One bridge key gets a label, the other a join", 18.0, INK, True)
    text(ax, 35, 72, f"TURSpider concert bridge  /  {witness['physical_table']}", 10.1, MUTED)
    columns = ((35, "Physical catalog"), (288, "Compiler decision"), (541, "Compiled catalog"))
    for x, label in columns:
        text(ax, x, 124, label, 11.5, INK, True)
        rule(ax, [(x, 145), (x + 218, 145)], MUTED)

    lanes = (
        (165, RUST, (
            ("Concert key", concert["field"], "Declaration points to itself"),
            ("Same-column guard", "Skips the semantic relation", "Later pass admits the field"),
            (concert["own_label"], "Searchable field label", "Agent still needs the concert join"),
        )),
        (293, TEAL, (
            ("Singer key", singer["field"], f"Targets {target}"),
            ("Distinct target field", "Resolves to the singer key", "Stores the semantic relation"),
            ("Default semantic join", "Links the bridge to the singer", "Available to the SQL join tool"),
        )),
    )
    for y, color, cells in lanes:
        for (x, _), (name, action, summary) in zip(columns, cells):
            ax.add_patch(Rectangle((x, y), 218, 101, facecolor="#F1F6F6",
                                   edgecolor="none", zorder=0))
            text(ax, x + 12, y + 23, name, 10.6, color, True)
            text(ax, x + 12, y + 52, action, 9.5, INK)
            text(ax, x + 12, y + 76, summary, 8.6, MUTED)
        arrow(ax, (258, y + 51), (282, y + 51), color, 1.3)
        arrow(ax, (511, y + 51), (535, y + 51), color, 1.3)

    rule(ax, [(35, 428), (759, 428)])
    text(ax, 35, 452, "The original data still supports the concert join.", 10.8, INK, True)
    text(ax, 35, 478, f"Joining the bridge to the concert table reproduced all {rows} singer–concert pairs in SQLite.",
         9.3, MUTED)
    save(fig, "turspider-concert-key-paths")


def flight_role_equivalence():
    source = ROOT / "results/structure/turspider-flight-role-observability.json"
    audit = json.loads(source.read_text())
    catalog = audit["catalog_surfaces"]
    assert all(not case["route"] for case in catalog["raw"]["routes"])
    assert all("kalkış_limanı" in case["route"][0] for case in catalog["ontology"]["routes"])
    original = audit["original"]
    assert original["directed_route_pairs_with_reversed_count_difference"] == 0
    before, _, after = audit["controlled_redirect"]["observations"]
    question_by_role = {case["role"]: case["id"] for case in audit["cases"]}

    fig, ax = page(551)
    text(ax, 34, 37, "When arrival and departure totals agree", 19, INK, True)
    text(ax, 35, 73, f"TURSpider flight questions · Exact SQLite replay on {audit['database']}", 10.4, MUTED)

    section(ax, "A", 114, "Both keys exist. The compiled catalog highlights one.")
    for x, title, first, second, color in (
        (35, "Raw catalog", "Departure and arrival columns", "The tool emits no JOIN line.", INK),
        (409, "Compiled catalog", "Both columns reference Airports", "The JOIN line uses the departure key.", TEAL),
    ):
        ax.add_patch(Rectangle((x, 137), 354, 84, facecolor="#F1F6F6", edgecolor="none", zorder=0))
        text(ax, x + 12, 157, title, 11.1, color, True)
        text(ax, x + 12, 183, first, 9.8)
        text(ax, x + 12, 204, second, 9.5, MUTED)

    rule(ax, [(35, 240), (764, 240)])
    section(ax, "B", 266, "The same queries expose the difference after a source edit")
    text(ax, 310, 306, f"Original SQLite · {original['flights']:,} flights", 10.3, INK, True, "center")
    text(ax, 310, 327, "City with the most flights", 8.8, MUTED, ha="center")
    text(ax, 618, 306, f"Illustration · {after['redirected_arrival_rows']} arrivals redirected", 10.3, INK, True, "center")
    text(ax, 618, 327, "Albany arrivals sent to Anchorage", 8.8, MUTED, ha="center")

    for y, role, label in ((369, "kalkış_limanı", "Departure key"), (431, "varış_limanı", "Arrival key")):
        question = question_by_role[role]
        original_city = before["reference_results"][question][0][0].strip()
        edited_city = after["reference_results"][question][0][0].strip()
        changed = original_city != edited_city
        shade, tone = ("#F7ECE8", RUST) if changed else ("#EAF3F2", TEAL)
        text(ax, 35, y - 7, label, 10.4, INK, True)
        text(ax, 35, y + 13, role, 8.9, MUTED)
        ax.add_patch(Rectangle((188, y - 22), 244, 44, facecolor="#EAF3F2", edgecolor="none", zorder=0))
        text(ax, 310, y, original_city, 12.3, TEAL, True, "center")
        arrow(ax, (442, y), (484, y), tone)
        ax.add_patch(Rectangle((496, y - 22), 244, 44, facecolor=shade, edgecolor="none", zorder=0))
        text(ax, 618, y, edited_city, 12.3, tone, True, "center")

    rule(ax, [(35, 475), (764, 475)])
    text(ax, 35, 497, f"Each route has equally many reverse flights. Arrival and departure counts agree in all {original['city_counts_equal']} cities.",
         9.15, INK)
    text(ax, 35, 521, "The source edit holds departures fixed. Benchmark scores use the original data.", 9.1, MUTED)
    save(fig, "turspider-flight-role-equivalence")


if __name__ == "__main__":
    agentic_design()
    transcript_validation()
    concert_key_paths()
    flight_role_equivalence()
