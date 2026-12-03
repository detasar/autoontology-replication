"""Render the Turkish paired outcomes and two SQLite literal replays."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


INK = "#172334"
SECONDARY = "#536172"
RULE = "#CCD0CD"
GAIN = "#00665D"
LOSS = "#A43F32"
SHADE = "#DCEDE5"


def load_report(root, name):
    return json.loads((root / "results" / "turspider" / name).read_bytes())


def comparison(case, arm):
    return case["by_arm"][arm]["original"]["primary_set"]


def render(root, output):
    census = load_report(root, "database-outcomes.json")
    flight = census["database"]["uçuş_2"]["unordered_execution"]
    other = census["leaving_out_flight_database"]["unordered_execution"]
    stops = load_report(root, "flight-budget-audit.json")
    missing_losses = sum(
        case["accepted_primary"] == {"raw": "correct", "ontology": "generation_budget_exhausted"}
        for case in stops["cases"]
    )
    discordance = load_report(root, "flight-discordance.json")
    diagnosis = discordance["categories"]
    assert sum(row["gains"] for row in diagnosis.values()) == flight["transitions"]["0->1"]
    assert sum(row["losses"] for row in diagnosis.values()) == flight["transitions"]["1->0"]
    assert missing_losses == diagnosis["missing_submission"]["losses"]
    deck = load_report(root, "selected-case-replays.json")
    cases = {int(case["id"].split(":")[1]): case for case in deck["cases"]}
    anthony, aberdeen = cases[186], cases[210]
    airport_rows = [comparison(anthony, a)["rows"]["count"] for a in ("raw", "ontology")]
    flight_counts = [comparison(aberdeen, a)["rows"]["snapshot"][0][0][1] for a in ("raw", "ontology")]
    expected_rows = anthony["reference"]["primary_set"]["rows"]["count"]
    expected_count = aberdeen["reference"]["primary_set"]["rows"]["snapshot"][0][0][1]
    assert (
        flight["n"], other["n"], flight["net_correct"], other["net_correct"], missing_losses
    ) == (80, 954, -12, 0, 3)
    assert airport_rows == [0, 1] and flight_counts == [0, 21]
    assert (expected_rows, expected_count) == (1, 0)

    figure = plt.figure(figsize=(12, 9.4), facecolor="#FFFEFA")
    ax = figure.add_axes((0.045, 0.045, 0.91, 0.91), xlim=(0, 100), ylim=(0, 100))
    ax.set_axis_off()

    def label(x, y, value, size=13, color=INK, bold=False, align="left"):
        ax.text(x, y, value, color=color, fontsize=size, fontweight="bold" if bold else "normal",
                ha=align, va="center", family="DejaVu Serif" if size >= 25 else "DejaVu Sans")

    label(0, 98, "Where the TURSpider loss occurred", 26, bold=True)
    label(0, 92.4, f"Paired SQLite execution · {flight['n'] + other['n']:,} Turkish questions · "
          "same SQL agent and database within each pair", 13, SECONDARY)
    label(0, 85.4, "A", 16, GAIN, True)
    label(5.8, 85.4, "The flight database accounts for the entire net loss", 16, bold=True)
    label(44, 79.9, "Lost matches", 11.6, LOSS, align="center")
    label(70, 79.9, "Gained matches", 11.6, GAIN, align="center")
    label(96, 79.9, "Net correct", 11.6, SECONDARY, align="right")
    center, scale = 57, 0.59
    ax.vlines(center, 62.3, 77.4, color=RULE, linewidth=1.6)
    for position, title, result in [(73, "Flight database", flight), (65.5, "Other 19 databases", other)]:
        lose = result["transitions"]["1->0"]
        gain = result["transitions"]["0->1"]
        label(0, position + 1.65, title, 13, bold=True)
        label(0, position - 2.2, f"{result['n']:,} paired questions", 11, SECONDARY)
        for width, start, color in [(lose, center - scale * lose, LOSS), (gain, center, GAIN)]:
            ax.add_patch(Rectangle((start, position - 2.1), scale * width, 4.2, color=color, linewidth=0))
        label(center - scale * lose - 1.15, position, str(lose), 13, LOSS, True, "right")
        label(center + scale * gain + 1.15, position, str(gain), 13, GAIN, True)
        net = result["net_correct"]
        net_label = f"{net:+d}".replace("-", "−") if net else "0"
        label(96, position, net_label, 15, LOSS if net < 0 else INK, True, "right")
    ax.hlines(60, 0, 99, color=RULE, linewidth=1.2)

    label(0, 55.8, "B", 16, GAIN, True)
    label(5.8, 55.8, f"Accounting for all {discordance['paired_disagreements']} flight disagreements", 16, bold=True)
    label(5.8, 51, "Difference in the saved queries or submissions", 11.8, bold=True)
    label(73, 51, "Lost matches", 11.8, LOSS, True, "center")
    label(90, 51, "Recovered matches", 11.8, GAIN, True, "center")
    for y, title, key in (
        (46.6, "City predicate", "city_predicate"),
        (42.7, "Returned columns", "projection"),
        (38.8, "Choice among tied airlines", "tied_extremum"),
        (34.9, "No final SQL submission", "missing_submission"),
    ):
        ax.hlines(y - 1.94, 5.8, 99, color=RULE, linewidth=.55)
        label(5.8, y, title, 12.3)
        label(73, y, str(diagnosis[key]["losses"]), 12.8, LOSS, True, "center")
        label(90, y, str(diagnosis[key]["gains"]), 12.8, GAIN, True, "center")
    label(0, 29.6, "A single SQL change reproduced the reference for each of the 15 mismatching submissions.",
          11.5, SECONDARY)
    ax.hlines(26.4, 0, 99, color=RULE, linewidth=1.2)

    label(0, 22.2, "C", 16, GAIN, True)
    label(5.8, 22.2, "The reference keeps the city's trailing space for Anthony", 16, bold=True)
    columns = (0, 39, 61, 85)
    for x, val in zip(columns, ("Question", "Raw output", "Compiled output", "Reference"), strict=True):
        label(x, 17.5, val, 12, bold=True)
    for y, title, raw, compiled, expected, raw_right in (
        (12.7, "Anthony airport (#186)", f"{airport_rows[0]} airport rows", f"{airport_rows[1]} airport row", f"{expected_rows} airport row", False),
        (6.7, "Aberdeen arrivals (#210)", f"{flight_counts[0]} flights", f"{flight_counts[1]} flights", f"{expected_count} flights", True),
    ):
        ax.add_patch(Rectangle((0, y - 2.4), 99, 4.8, color=SHADE, linewidth=0))
        label(1, y, title, 12.2, bold=True)
        label(columns[1], y, raw, 12.2, GAIN if raw_right else LOSS, True)
        label(columns[2], y, compiled, 12.2, LOSS if raw_right else GAIN, True)
        label(columns[3], y, expected, 12.2)
    label(0, 1.4, "The compiled SQL kept the stored space in both cases. Scores compare unordered SQLite result sets.", 11.5, SECONDARY)
    output.mkdir(parents=True, exist_ok=True)
    figure.savefig(output / "turspider-paired-outcomes.png", dpi=150, facecolor="#FFFEFA")
    figure.savefig(output / "turspider-paired-outcomes.pdf", facecolor="#FFFEFA",
                   metadata={"CreationDate": None, "ModDate": None, "Title": "TURSpider paired outcomes"})
    plt.close(figure)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=Path("."))
    cli.add_argument("output", nargs="?", type=Path, default=Path("media/figures"))
    args = cli.parse_args()
    render(args.root, args.output)
