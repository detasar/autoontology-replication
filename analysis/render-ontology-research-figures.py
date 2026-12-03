"""Draw the ontology and join-role figures locally from the release's frozen catalog, graph and audit records."""
import json
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "media" / "figures"
INK, MUTED, TEAL, RUST = "#172334", "#536172", "#00665D", "#A43F32"
LINE, PALE, LIGHT_TEAL = "#CCD0CD", "#EFECE3", "#DCEDE5"
mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})


def evidence(name):
    return json.loads((ROOT / "results" / (name + ".json")).read_text(encoding="utf-8"))


def page(height):
    fig = plt.figure(figsize=(7.5, height / 100), facecolor="#FFFEFA")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 750), ylim=(height, 0))
    ax.axis("off")
    return fig, ax


def label(ax, x, y, words, *, size=9.4, color=INK, bold=False, align="left", mono=False):
    ax.text(x, y, words, fontsize=size, color=color, ha=align, va="center",
            fontfamily="DejaVu Sans Mono" if mono else "DejaVu Sans",
            weight="bold" if bold else "normal", linespacing=1.25)


def rule(ax, x1, y1, x2, y2, *, color=LINE, width=.75, style="-"):
    ax.plot([x1, x2], [y1, y2], color=color, linewidth=width, linestyle=style,
            solid_capstyle="butt", zorder=1)


def arrow(ax, x1, y1, x2, y2, *, color=MUTED, width=1.35):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                shrinkA=0, shrinkB=0, mutation_scale=9.5,
                                linewidth=width, color=color, zorder=2))


def title(ax, headline, subtitle):
    ax.text(30, 31, headline, fontsize=17, family="DejaVu Serif",
            weight="bold", color=INK, va="center")
    label(ax, 31, 62, subtitle, size=9.7, color=MUTED)


def panel(ax, y, letter, heading):
    label(ax, 32, y, letter, size=11, bold=True, color=TEAL)
    ax.text(56, y, heading, fontsize=11.5, family="DejaVu Serif",
            weight="bold", color=INK, va="center")


def table(ax, x, y, width, name, fields):
    header, row = 29, 31
    height = header + row * len(fields)
    ax.add_patch(Rectangle((x, y), width, height, facecolor="white",
                           edgecolor=LINE, linewidth=.9))
    ax.add_patch(Rectangle((x, y), width, header, facecolor=PALE, edgecolor="none"))
    label(ax, x + 12, y + header / 2, name, size=10, bold=True, mono=True)
    for n, field in enumerate(fields):
        top = y + header + row * n
        rule(ax, x, top, x + width, top)
        label(ax, x + 12, top + row / 2, field, size=9.6, mono=True)
    return [y + header + row * (n + .5) for n in range(len(fields))]


def save(fig, stem, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    for extension in ("png", "pdf"):
        metadata = {"Title": name}
        if extension == "pdf":
            metadata["CreationDate"] = None
            metadata["ModDate"] = None
        fig.savefig(FIGURES / f"{stem}.{extension}", dpi=240, metadata=metadata)
    plt.close(fig)


def catalog_figure():
    bird = evidence("structure/ontology-structure-evidence")["bird"]
    census = evidence("bird/inferred-join-census")
    product, card = bird["product_join"], bird["card_join"]
    card_row = next(row for row in census["pairs"] if row["source_column"] == "multiverseId")
    product_row = next(row for row in census["pairs"] if row["database"] == "debit_card_specializing")
    identity = next(row for row in census["same_entity_witness"]["matches"]
                    if row["inferred_source_column"] == card_row["source_column"])
    assert card_row["default_join_path"] and product_row["default_join_path"]
    assert card["identity_witness"] == census["same_entity_witness"]["declared_relationship"]
    assert (card_row["source_table"] + "." + card_row["source_column"]) == card["source"]
    assert (card_row["target_table"] + "." + card_row["target_column"]) == card["target"]
    assert product_row["all_matching_values"] == product["matched_distinct"]
    assert product_row["all_distinct_nonnull_source_values"] == product["observed_distinct_nonnull"]
    assert product["target_column"]["primary_key"]
    assert identity["same_card_uuid_rows"] == card["same_card_uuid_rows"]
    assert identity["join_rows"] == card["join_rows"]
    terminal = evidence("structure/bird-terminal-exposure")["references"]
    product_usage = evidence("structure/bird-product-terminal-join")["status"]
    assert all(terminal[a]["external_id_column_references"] == 0 for a in ("raw", "ontology"))
    assert all(product_usage[a]["explicit_join_count"] == 0 for a in ("raw", "ontology"))
    route_replay = evidence("structure/bird-card-join-presentation")["compiled"]
    paths = [entry["paths"] for entry in route_replay["context_replays"]]
    selected = paths[0][0]["path"][0]
    assert card["source"] == f"{selected['source_table']}.{selected['source_column']}"
    assert card["target"] == f"{selected['target_table']}.{selected['target_column']}"
    assert paths[1][0]["path"][0]["target_column"] == card_row["source_column"]
    assert not paths[2]
    restored = paths[3][0]["path"][0]
    assert restored["source_column"] == restored["target_column"] == "uuid"
    fig, ax = page(604)
    name = "How a default join mismatches card identity"
    title(ax, name, "Two default joins proposed by Auto Ontology in the BIRD catalog")
    panel(ax, 104, "A", "Debit Card Specializing")
    psource, pfield = product["source"].split(".")
    ptarget, pkey = product["target"].split(".")
    y, = table(ax, 33, 127, 170, psource, [pfield])
    table(ax, 336, 127, 133, ptarget, [pkey])
    arrow(ax, 203, y, 335, y, color=TEAL)
    label(ax, 269, y - 14, "proposed join", color=TEAL, align="center", size=8.7)
    label(ax, 499, 140, f"{product['matched_distinct']} / {product['observed_distinct_nonnull']}",
          size=17, bold=True, color=TEAL)
    label(ax, 500, 168, "distinct product IDs matched")
    label(ax, 500, 186, "the target primary key.", color=MUTED)
    rule(ax, 32, 214, 718, 214)
    panel(ax, 243, "B", "Card Games")
    source_t, source_f = card["source"].split(".")
    target_t, target_f = card["target"].split(".")
    key_src, key_dst = card["identity_witness"].split(" REFERENCES ")
    assert key_src.split(".")[0] == target_t and key_dst.split(".")[0] == source_t
    y1, y2 = table(ax, 34, 268, 170, source_t, [source_f, key_dst.split(".")[1]])
    table(ax, 448, 268, 174, target_t, [target_f, key_src.split(".")[1]])
    arrow(ax, 204, y1, 447, y1, color=RUST)
    label(ax, 325, y1 - 12, "JOIN chosen in both table orders", size=9.1, color=RUST, align="center")
    arrow(ax, 448, y2, 205, y2, color=INK)
    label(ax, 325, y2 - 12, "declared card identity", size=9.1, color=INK, align="center")

    label(ax, 34, 389, "Value membership", size=11.3, bold=True)
    label(ax, 34, 412, "Distinct source IDs found in the target", size=9.0, color=MUTED)
    for y, heading, hits, total in [
        (444, "Audit sample", card_row["matching_values"], card_row["source_distinct_examined"]),
        (487, "Full column", card_row["all_matching_values"], card_row["all_distinct_nonnull_source_values"]),
    ]:
        label(ax, 34, y, heading, size=9.2)
        label(ax, 340, y, f"{hits:,} / {total:,}", size=10.0, bold=True, align="right")
        ax.add_patch(Rectangle((34, y + 10), 306, 7, facecolor=PALE, edgecolor="none"))
        ax.add_patch(Rectangle((34, y + 10), 306 * hits / total, 7, facecolor=TEAL, edgecolor="none"))
    rule(ax, 374, 381, 374, 509)
    label(ax, 400, 389, "Record identity", size=11.3, bold=True)
    label(ax, 400, 412, "Row pairs produced by the proposed join", size=9, color=MUTED)
    label(ax, 400, 453, f"{identity['same_card_uuid_rows']:,} / {identity['join_rows']:,}",
          size=18.6, color=RUST, bold=True)
    label(ax, 400, 485, "pairs had the same declared card UUID.", size=9.6)
    rule(ax, 32, 528, 718, 528)
    label(ax, 32, 548, "Tool replay", size=9.4, bold=True)
    label(ax, 32, 567, "Removing the external-ID path recovered the UUID join when foreign_data came first.", size=9.1)
    label(ax, 32, 585, "The available final Card Games queries used none of the audited external IDs.", size=9.0, color=MUTED)
    save(fig, "catalog-identity", name)


def multi_role_figure():
    record = evidence("structure/multispider-default-role-replay")
    structural = evidence("structure/multispider-role-scorer-replay")
    assert structural["execution_result_replay_count"] == record["total_replays"]
    assert structural["author_accepts_execution_difference"] == record["different_result_set_replays"]
    result = record["native_friend_table_replay"]
    witness = next(item for role in record["roles"] for item in role["one_condition_replays"]
                   if item["published_dev_index"] == result["spanish_dev_index"])
    first, second = "student_id", "friend_id"
    assert result["compiled"]["friend_column_references"] == {
        first: "main.Highschooler.ID", second: "main.Highschooler.ID"
    }
    assert all(first in " ".join(replay["join_lines"]) for replay in result["compiled"]["routes"])
    assert result["gold_returns_one_friend_other_than_the_named_student"]
    assert result["replacement_returns_the_named_student"]
    assert witness["original_distinct_result_rows"] == witness["changed_distinct_result_rows"] == 1
    assert witness["result_rows_in_common"] == 0

    fig, ax = page(503)
    name = "How a join confuses a student with a friend"
    title(ax, name, f"MultiSpider School Network · Spanish dev item {result['spanish_dev_index']} (zero-based)")
    label(ax, 32, 108, "List a student's friends", size=13.0, bold=True)
    label(ax, 32, 131, "The same student table appears twice, once for each role in a friendship.", size=9.4, color=MUTED)

    left_y, = table(ax, 33, 161, 168, "Highschooler T2", ["ID"])
    start_y, end_y = table(ax, 298, 161, 149, "Friend", [first, second])
    right_y, = table(ax, 546, 192, 170, "Highschooler T3", ["ID"])
    assert (left_y,right_y) == (start_y,end_y)
    arrow(ax, 298, start_y, 202, left_y, color=TEAL)
    arrow(ax, 447, end_y, 545, right_y, color=INK)
    label(ax, 250, start_y-13, "Default join", align="center", size=8.6, color=TEAL)
    label(ax, 496, end_y-13, "Other role", align="center", size=8.6)
    label(ax, 33, 270, "Student named in the question", size=9.2, bold=True)
    label(ax, 546, 270, "Friend in the answer", size=9.2, bold=True)

    for x, color, heading, body in (
        (33, TEAL, "Reference SQL", "One name, belonging to Kyle's friend"),
        (385, RUST, "Use student_id for both aliases", "One name, Kyle himself"),
    ):
        ax.add_patch(Rectangle((x,302),332,84,facecolor="#F5F8F9",edgecolor=LINE,linewidth=.8))
        label(ax, x+13, 322, heading, size=10.4, color=color, bold=True)
        label(ax, x+13, 345, body, size=9.9)
    label(ax, 47, 369, "Uses both declared roles", size=8.9, color=MUTED)
    label(ax, 398, 369, "Zero rows in common with the reference", size=8.9, color=MUTED)

    rule(ax, 32, 407, 718, 407)
    label(ax, 32, 429, "The tool replay displayed both references on the columns and suggested student_id as the JOIN.",
          size=9.1, color=MUTED)
    accepted = structural["author_exact_match_count"]
    changed = structural["author_accepts_execution_difference"]
    unique = structural["distinct_sql_pair_count"]
    changed_unique = structural["distinct_sql_pairs_with_a_different_execution_result"]
    label(ax, 32, 449, f"The author structural scorer accepted all {accepted} items ({unique} distinct query pairs).",
          size=9.1, color=MUTED)
    label(ax, 32, 469, f"SQLite results changed for {changed} items, covering {changed_unique} of the {unique} distinct pairs.",
          size=9.1, color=MUTED)
    save(fig, "multispider-join-roles", name)


def multispider_scoring_figure():
    data = evidence("multispider/summary")
    parser = evidence("multispider/author-parser-diagnostics")
    execution = data["primary_assigned_spanish"]
    pair = execution["comparison"]
    count = pair["n"]
    cases = execution["binary_transitions"]
    raw = cases["1->1"] + cases["1->0"]
    compiled = cases["1->1"] + cases["0->1"]
    assert sum(cases.values()) == count
    official = data["secondary_author_assigned_spanish"]
    prefix = parser["prefix_only_pairs"]
    witness = parser["prefix_witness"]
    assert prefix["net_structural_matches"] == prefix["structural_gains"] - prefix["structural_losses"]
    title_text = "The structural score changes while the rows agree"
    fig, ax = page(575)
    title(ax, title_text, f"MultiSpider · {count:,} Spanish questions · {pair['clusters']} SQLite databases · matched catalogs")
    panel(ax, 104, "A", "SQLite execution compares the rows returned by each query")
    label(ax, 139, 148, "Raw catalog", size=10, color=MUTED, bold=True, align="center")
    label(ax, 578, 148, "Compiled catalog", size=10, color=TEAL, bold=True, align="center")
    label(ax, 139, 178, f"{raw:,} / {count:,}", size=18, bold=True, align="center")
    label(ax, 578, 178, f"{compiled:,} / {count:,}", size=18, bold=True, color=TEAL, align="center")
    label(ax, 356, 158, f"{cases['0->1']} gains and {cases['1->0']} losses", size=9.4, bold=True, align="center")
    arrow(ax, 242, 180, 469, 180, color=MUTED, width=1.1)
    lo, hi = pair["bootstrap_95"]
    label(ax, 33, 224, f"Paired change {100*pair['delta']:+.2f} percentage points · 95% database interval {100*lo:+.2f} to {100*hi:+.2f}",
          size=9.0, color=MUTED)
    rule(ax, 32, 247, 719, 247)

    panel(ax, 279, "B", "The structural grader must first parse each query")
    columns = [
        ("correct", TEAL, "white", "Structural match"),
        ("structural_mismatch", PALE, INK, "Other parsed structure"),
        ("prediction_parse_error", "#EED9D3", "#71372A", "Could not parse"),
    ]
    first_x = 175
    bar_width = 530
    for y, arm, counts in ((324, "Raw catalog", official["raw_statuses"]),
                           (368, "Compiled catalog", official["compiled_statuses"])):
        assert sum(counts.values()) == count
        label(ax, 35, y, arm, size=9.2, bold=True)
        left = first_x
        for key, background, foreground, _ in columns:
            amount = counts[key]
            width = bar_width * amount / count
            ax.add_patch(Rectangle((left, y - 14), width, 28, facecolor=background,
                                   edgecolor="white", linewidth=.9))
            label(ax, left + width / 2, y, f"{amount:,}", size=9.2,
                  color=foreground, bold=True, align="center")
            left += width
    for x, (_, background, _, descriptor) in zip((35, 249, 510), columns, strict=True):
        ax.add_patch(Rectangle((x, 405), 12, 12, facecolor=background, edgecolor=LINE, linewidth=.4))
        label(ax, x + 20, 411, descriptor, size=9)
    rule(ax, 32, 438, 719, 438)
    label(ax, 32, 467, f"{prefix['verified_equal_ordered_results']} pairs differed only by the optional SQLite main. prefix",
          size=11.2, bold=True)
    label(ax, 32, 496, f"All returned identical ordered rows. The prefix difference accounts for "
                         f"{prefix['net_structural_matches']} of the 41 net structural matches.",
          size=9.1, color=MUTED)
    label(ax, 32, 525, f"Example · Both queries counted {witness['source_result_count']} employees. The structural grader accepted the unprefixed form.",
          size=9.0)
    label(ax, 32, 551, f"Scores use unmodified submissions. All counts refer to the same {count:,} assigned questions.",
          size=8.5, color=MUTED)
    save(fig, "multispider-scoring-paths", title_text)


def multispider_case_figure():
    replay = evidence("multispider/selected-case-replays")
    records = {int(row["id"].split(":")[1]): row for row in replay["cases"]}

    def outcome(case, language, arm, repair=None):
        record = records[case]["wordings"][language][arm]
        return record["observed"] if repair is None else record["replays"][repair]["outcome"]

    def branch(ax, y, label_text, detail, result, color):
        label(ax, 35, y, label_text, size=9.7, bold=True, color=color)
        label(ax, 183, y, detail, size=9.2)
        label(ax, 714, y, result, size=9.2, bold=True, color=color, align="right")

    singer = records[36]
    n = singer["source_notes"]["singers"]
    joined = singer["reference"]["distinct_rows"]
    raw = outcome(36, "es", "raw")
    assert n == raw["distinct_rows"] and joined == raw["overlap_with_reference"]
    assert outcome(36, "es", "raw", "require_concert_appearance")["matches_reference"]
    assert singer["source_notes"]["singers_with_no_concert_link"] == n - joined == 1
    car = records[98]
    old = outcome(98, "en", "raw")
    repaired = outcome(98, "en", "raw", "join_to_the_car_name_record")
    assert repaired == outcome(98, "en", "ontology") and repaired["matches_reference"]
    physical = car["source_notes"]["qualifying_distinct_car_records"]
    assert car["source_notes"]["declared_foreign_keys"]["cars_data"] == [["Id", "car_names", "MakeId"]]
    airport = records[216]
    assert airport["source_notes"]["physical_destination_values_for_trimmed_code"] == ["' ASY'"]
    profile = evidence("structure/sql-catalog-profile")["spanish_airport_case_lookup"]
    view = profile["compiled"]["flight_2.flights.DestAirport"]
    assert view["rendered_examples_include_exact_target_code_with_space"]
    assert view["examples_with_leading_space"] == view["rendered_examples"]
    plain = outcome(216, "es", "raw")
    padded = outcome(216, "es", "ontology")
    assert outcome(216, "es", "ontology", "trim_source_airport_code_for_exact_lookup") == padded
    assert outcome(216, "es", "ontology", "use_the_unpadded_reference_literal") == plain
    assert plain["matches_reference"] and not padded["matches_reference"]

    name = "Three choices that changed a result set"
    fig, ax = page(666)
    title(ax, name, "MultiSpider · Selected submitted queries and read-only replays · Original databases")
    panel(ax, 103, "A", "An outer join included a singer with no concert")
    label(ax, 33, 133, f"Spanish · {n} singers in the database, {joined} recorded in the concert bridge", size=9.5, color=MUTED)
    branch(ax, 166, "Raw catalog", "LEFT JOIN kept the zero-concert singer", f"{n} rows · one extra", RUST)
    branch(ax, 195, "Compiled catalog", "INNER JOIN required a recorded appearance", f"{joined} matching rows", TEAL)
    label(ax, 35, 226, "Changing only the raw join type recovered the reference. Both English queries already matched.",
          size=8.8, color=MUTED)
    rule(ax, 32, 251, 719, 251)
    panel(ax, 282, "B", "The same integer belonged to a different key")
    label(ax, 33, 311, f"English · {physical} below-average-weight car records share the reference filter", size=9.5, color=MUTED)
    branch(ax, 343, "Raw catalog", "Joined cars_data.Id to model_list.ModelId",
           f"{old['overlap_with_reference']} of {repaired['distinct_rows']} models", RUST)
    branch(ax, 374, "Compiled catalog", "Joined cars_data.Id to car_names.MakeId",
           f"All {repaired['distinct_rows']} models", TEAL)
    label(ax, 35, 405, f"Changing only the raw join reproduced all {repaired['returned_rows']} reference rows. Both Spanish queries matched.",
          size=8.8, color=MUTED)
    rule(ax, 32, 430, 719, 430)
    panel(ax, 461, "C", "A stored space changed which answer earned credit")
    label(ax, 33, 491, "Spanish · The physical airport code has one leading space before ASY", size=9.5, color=MUTED)
    branch(ax, 524, "Raw catalog", "Found no row for the unpadded reference literal",
           f"{plain['scalar']} · matches reference", TEAL)
    branch(ax, 555, "Compiled catalog", "Used the padded code exactly as stored",
           f"{padded['scalar']} · disagrees with reference", RUST)
    samples = view["examples_with_leading_space"]
    label(ax, 35, 587, f"Compiled lookup replay · {samples} padded examples, including ' ASY'. Trimming also counted one flight.",
          size=8.8, color=MUTED)
    rule(ax, 32, 610, 719, 610)
    label(ax, 32, 635, "Replays isolate SQL decisions on the frozen databases. The catalog view that prompted each choice remains open.",
          size=8.5, color=MUTED)
    save(fig, "multispider-case-mechanisms", name)


def bird_frame_profile_figure():
    profile = evidence("structure/sql-catalog-profile")["bird_frame_version_profile_replay"]
    case = evidence("bird/shared-failures")["case"]
    assert profile["source_sha256"] == case["source_database_sha256"]
    assert profile["same_format_as_frozen_compiled_lookup"]
    assert profile["same_cached_examples_as_frozen_compiled_lookup"]
    assert profile["sample_with_one_future_format"] is None
    samples = profile["sample_frame_version_value_counts"]
    initial = profile["most_frequent_values_in_unordered_prefix"]
    expanded = profile["after_low_cardinality_distinct_expansion"]
    assert sum(samples.values()) == profile["profile_rows"] and len(initial) == 3 and len(expanded) == 5
    (submitted, submitted_count), = case["typed_results"]["original_ontology"]
    (reference, reference_count), = case["typed_results"]["reference"]
    assert case["typed_results"]["outer_0_inner_0"] == [[submitted, submitted_count]]
    assert case["typed_results"]["outer_1_inner_1"] == [[reference, reference_count]]

    name = "Where the year-format hint came from"
    fig, ax = page(595)
    title(ax, name, "BIRD · Card Games question 69 · Original SQLite table and saved SQL")
    panel(ax, 104, "A", f"The first {profile['profile_rows']:,} rows gave the format helper three year strings")
    label(ax, 34, 132, "Count in the replayed row sample", size=9.6, color=MUTED)
    for row, value in enumerate(initial):
        y = 163 + 26 * row
        count = samples[value]
        label(ax, 35, y, value, size=9.5, mono=True)
        width = 300 * count / profile["profile_rows"]
        ax.add_patch(Rectangle((105, y - 5), width, 10, facecolor=TEAL, edgecolor="none"))
        label(ax, 116 + width, y, f"{count:,} rows", size=9)
    arrow(ax, 353, 187, 412, 187)
    ax.add_patch(Rectangle((430, 148), 283, 77, facecolor=LIGHT_TEAL, edgecolor="none"))
    label(ax, 450, 169, "Format detected from these rows", size=10, bold=True)
    label(ax, 450, 201, profile["row_sample_format"], size=14, bold=True, color=TEAL, mono=True)
    rule(ax, 32, 247, 719, 247)

    panel(ax, 276, "B", "A separate distinct-value lookup added two strings to the examples")
    label(ax, 34, 306, "Full compiled column view · The format field still reads YYYY", size=9.6, color=MUTED)
    for i, value in enumerate(expanded):
        x = 35 + 132 * i
        fill = PALE if value in samples else LIGHT_TEAL
        ax.add_patch(Rectangle((x, 326), 117, 38, facecolor=fill, edgecolor="none"))
        label(ax, x + 58.5, 345, repr(value), size=11, bold=True, mono=True, align="center")
    label(ax, 35, 389, "Giving the format helper the nonyear example 'future' yields no common notation.",
          size=9.4, color=MUTED)
    rule(ax, 32, 413, 719, 413)

    panel(ax, 442, "C", "Both submitted queries used the text maximum")
    label(ax, 35, 476, "Saved SQL · text comparison", size=10.1, bold=True)
    label(ax, 372, 476, repr(submitted), size=10.8, mono=True)
    label(ax, 713, 476, f"{submitted_count:,} cards", size=10.1, bold=True, color=RUST, align="right")
    label(ax, 35, 508, "Replay · two numeric casts", size=10.1, bold=True)
    label(ax, 372, 508, repr(reference), size=10.8, mono=True)
    label(ax, 713, 508, f"{reference_count:,} cards · matches reference", size=10.1, bold=True, color=TEAL, align="right")
    rule(ax, 32, 536, 719, 536)
    label(ax, 34, 563, "The replay verifies the stored cues. The original model's catalog view remains open.",
          size=9.2, color=MUTED)
    save(fig, "bird-frame-version-profile", name)


if __name__ == "__main__":
    catalog_figure()
    multi_role_figure()
    multispider_scoring_figure()
    multispider_case_figure()
    bird_frame_profile_figure()
