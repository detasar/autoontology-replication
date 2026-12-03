"""Summarize safe native run receipts without copying any prompts or outputs."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import json
import math
from pathlib import Path
from statistics import median

# USD per million tokens, Standard tier, short context, 27 November 2026.
RATES = {
    "gpt-6.1-sol": ("2", "0.10", "10"),
    "gpt-5.4-nano-2026-03-17": ("0.20", "0.02", "1.25"),
    "gpt-5.4-2026-03-05": ("2.50", "0.25", "15"),
    "gpt-5-2025-08-07": ("1.25", "0.125", "10"),
}


def read_rows(path):
    if not path.exists():
        return None
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def distributions(values):
    if not values:
        return {}
    values = sorted(values)
    index = max(0, math.ceil(0.95 * len(values)) - 1)
    return {"n": len(values), "p50": round(median(values), 4), "p95_nearest_rank": round(values[index], 4)}


def judge_usage(receipts):
    """Reconcile local call IDs internally; publish only neutral unresolved aliases."""
    if receipts is None:
        return None
    calls = {}
    anonymous = []
    for row in receipts:
        if row.get("kind") != "judge":
            continue
        key = row.get("call_id")
        if isinstance(key, str) and key:
            calls.setdefault(key, []).append(row)
        else:
            anonymous.append([row])
    groups = list(calls.values()) + anonymous
    usage = defaultdict(Counter)
    totals = Counter()
    unresolved = []
    for i, rows in enumerate(groups):
        terminal = [r for r in rows if r.get("status") != "started"]
        if not terminal:
            unresolved.append(f"call_{i+1:06d}")
            totals["unknown_usage_calls"] += 1
            totals["unknown_cost_calls"] += 1
            continue
        row = terminal[-1]
        tokens = row.get("tokens")
        reported = {k: v for k, v in tokens.items()
                    if k in {"input_tokens", "output_tokens", "total_tokens", "cache_read", "reasoning"}
                    and type(v) is int and v >= 0} if isinstance(tokens, dict) else {}
        # Provider model names are not arbitrary public strings.
        model = row.get("model")
        model = model if model in RATES else "UNREPORTED_OR_UNPRICED"
        values = usage[model]
        values["calls"] += 1
        if reported:
            totals["metered_calls"] += 1
            values["calls_with_reported_usage"] += 1
            for field, value in reported.items():
                values[field] += value
                values[field + "_reported_calls"] += 1
        else:
            totals["unknown_usage_calls"] += 1
        eligible = model in RATES and {"input_tokens", "output_tokens"} <= reported.keys()
        if eligible:
            totals["cost_estimable_calls"] += 1
            values["cost_estimable_calls"] += 1
            in_rate, cache_rate, out_rate = map(Decimal, RATES[model])
            cache = min(reported["input_tokens"], reported.get("cache_read", 0))
            amount = ((reported["input_tokens"]-cache)*in_rate + cache*cache_rate
                      + reported["output_tokens"]*out_rate)/Decimal(1_000_000)
            values["estimated_usd"] += amount
            if "cache_read" not in reported:
                values["estimated_calls_with_unknown_cache"] += 1
        else:
            totals["unknown_cost_calls"] += 1
            values["unknown_cost_calls"] += 1
    public = {}
    for model, values in sorted(usage.items()):
        public[model] = {k: (f"{v:.6f}" if isinstance(v, Decimal) else v) for k, v in values.items()}
    return {"calls": len(groups),
            **{k: totals[k] for k in ("metered_calls", "unknown_usage_calls", "cost_estimable_calls", "unknown_cost_calls")},
            "unresolved_start_count": len(unresolved), "unresolved_call_ids": unresolved,
            "usage_by_model": public,
            "estimate_note": "Standard rates; absent cache detail gets no discount. Estimates exclude unreported cache writes; final billing is unknown."}


def summarize_stage(root):
    receipts = read_rows(root / "receipts.jsonl")
    item_events = read_rows(root / "events.jsonl")
    calls = defaultdict(dict)
    outcomes = Counter()
    timing = defaultdict(list)
    usage = defaultdict(Counter)
    for entry in receipts or []:
        kind = entry.get("kind")
        state = entry.get("status")
        outcomes[(kind, state)] += 1
        if entry.get("call_id"):
            calls[(kind, entry["call_id"])][state] = entry
        if state == "ok" and isinstance(entry.get("seconds"), (float, int)):
            timing[kind].append(entry["seconds"])
        tokens = entry.get("tokens")
        if kind == "model" and state == "ok" and isinstance(tokens, dict):
            model = entry.get("model", "UNREPORTED")
            usage[model]["calls_with_reported_usage"] += 1
            for field in ("input_tokens", "output_tokens", "cache_read", "reasoning", "total_tokens"):
                if isinstance(tokens.get(field), int):
                    usage[model][field] += tokens[field]
    started_unresolved = sum("started" in v and len(v) == 1 for (k, _), v in calls.items() if k == "model")
    model_rows = {}
    for model, raw in sorted(usage.items()):
        values = dict(raw)
        if model in RATES:
            input_rate, cache_rate, output_rate = map(Decimal, RATES[model])
            hit_tokens = min(raw["input_tokens"], raw["cache_read"])
            amount = ((raw["input_tokens"] - hit_tokens) * input_rate + hit_tokens * cache_rate
                      + raw["output_tokens"] * output_rate) / Decimal(1_000_000)
            values["estimated_usd_excluding_unreported_cache_writes"] = f"{amount:.6f}"
        model_rows[model] = values
    item_times = [row["seconds"] for row in item_events or [] if row.get("status") == "ok" and isinstance(row.get("seconds"), (float, int))]
    return {
        "stage": root.name,
        "stage_available": root.is_dir(),
        "receipts_available": receipts is not None,
        "item_events_available": item_events is not None,
        "items_by_status": dict(Counter(e.get("status") for e in item_events if e.get("status") != "started")) if item_events is not None else None,
        "model_receipts_with_unresolved_start": started_unresolved if receipts is not None else None,
        "receipts_by_kind_and_status": [
            {"kind": k, "status": s, "n": n} for (k, s), n in sorted(outcomes.items())
        ] if receipts is not None else None,
        "model_usage": model_rows if receipts is not None else None,
        "judge_usage": judge_usage(receipts),
        "per_receipt_elapsed_seconds": {k: distributions(v) for k, v in sorted(timing.items())} if receipts is not None else None,
        "successful_item_seconds": distributions(item_times) if item_events is not None else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stages", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, help="Create a new JSON file; never replace an existing file")
    args = parser.parse_args()
    result = {"pricing_date": "2026-11-27", "price_basis": "https://developers.openai.com/api/docs/pricing",
                      "stages": [summarize_stage(p) for p in args.stages]}
    if args.output:
        # Direct script invocation also works without installing the repository.
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from aobench.artifacts import write_new
        write_new(args.output, result)
    else:
        print(json.dumps(result, indent=2))
