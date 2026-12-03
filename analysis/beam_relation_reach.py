"""Recompute source reach when links are hidden in the frozen BEAM graph."""
import argparse
from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics

from aobench.agentic_beam import SNAPSHOT_SHA, bound_file, read_regular
from aobench.agentic_memory import PAGE_SIZE


ROLES = ("about", "precedes", "refines", "supersedes")
VIEWS = ("2", "any_links", "any_links_and_source_lookup")
BASELINE = (Path(__file__).resolve().parents[1]
            / "results/structure/agentic-beam-single-anchor-reach.json")


RADII = (0,1,2,3,5,10)

def combine(values):
    out = 0
    for value in values:
        out |= value
    return out

def quantiles(values):
    ordered = sorted(values)
    def pct(q):
        return ordered[max(0, math.ceil(len(ordered) * q) - 1)]
    return {"minimum":ordered[0],"p10":pct(.10),"q1":pct(.25),
            "median":statistics.median(ordered),"q3":pct(.75),"p90":pct(.90),
            "maximum":ordered[-1]}

def graph_audit(data):
    passages = {p["id"]: i for i,p in enumerate(data["passages"])}
    def refs(ids):
        return combine(1 << passages[p] for p in ids)
    seeds = {row["id"]:refs(row["citations"]) for row in data["nodes"]}
    neighbors = {node:{} for node in seeds}
    degree = Counter(dict.fromkeys(seeds,0))
    for link in data["links"]:
        a,b = link["from"],link["to"]
        cited = refs(link["citations"])
        neighbors[a][b] = neighbors[a].get(b,0)|cited
        neighbors[b][a] = neighbors[b].get(a,0)|cited
        degree[a] += 1
        if b != a:
            degree[b] += 1
    total_cited = combine(seeds.values()) | combine(
        cited for rows in neighbors.values() for cited in rows.values()
    )
    components = []
    by_node = {}
    for node in sorted(seeds):
        if node in by_node:
            continue
        i = len(components)
        by_node[node] = i
        pending, members = [node], set()
        while pending:
            current = pending.pop()
            members.add(current)
            for other in neighbors[current]:
                if other not in by_node:
                    by_node[other] = i
                    pending.append(other)
        components.append(members)
    # A returned node or link lists its original passage IDs. The reverse
    # source lookup can jump to any node that cites a now-known passage.
    comp_node_refs = [combine(seeds[n] for n in group) for group in components]
    comp_refs = [base|combine(c for node in group for c in neighbors[node].values())
                 for base, group in zip(comp_node_refs,components)]
    assert total_cited == combine(comp_refs)
    citation_jumps = [[j for j,nrefs in enumerate(comp_node_refs) if j!=i and exposed & nrefs]
                      for i,exposed in enumerate(comp_refs)]
    comp_extended = []
    for i,cited in enumerate(comp_refs):
        seen, pending = {i}, [i]
        while pending:
            current = pending.pop()
            cited |= comp_refs[current]
            for other in citation_jumps[current]:
                if other not in seen:
                    seen.add(other)
                    pending.append(other)
        comp_extended.append(cited)
    incident_refs = {node:combine(row.values()) for node,row in neighbors.items()}
    active = dict(seeds)
    counts = {0:{node:r.bit_count() for node,r in active.items()}}
    for radius in range(1,max(RADII)+1):
        active = {node:active[node]|incident_refs[node]|combine(active[n] for n in row)
                  for node,row in neighbors.items()}
        if radius in RADII:
            assert all(active[n] & comp_refs[by_node[n]] == active[n] for n in active)
            counts[radius] = {node:r.bit_count() for node,r in active.items()}
    routes = {f"{r}":list(counts[r].values()) for r in RADII}
    routes["any_links"] = [comp_refs[by_node[n]].bit_count() for n in seeds]
    routes["any_links_and_source_lookup"] = [comp_extended[by_node[n]].bit_count() for n in seeds]
    paths_needed = [math.ceil(degree[n]/PAGE_SIZE) for n in seeds]
    assert all(0<=r<=total_cited.bit_count() for values in routes.values() for r in values)
    assert all(before <= after for before,after in zip(routes["any_links"],routes["any_links_and_source_lookup"]))
    biggest = max(range(len(components)), key=lambda i:(len(components[i]),comp_refs[i].bit_count()))
    summary = {"nodes":len(seeds),"stored_links":len(data["links"]),"indexed_passages":len(passages),
               "graph_cited_passages":total_cited.bit_count(),"weakly_connected_components":len(components),
               "singleton_components":sum(len(c)==1 for c in components),
               "nodes_with_no_incident_link":sum(d==0 for d in degree.values()),
               "largest_component_nodes":len(components[biggest]),
               "largest_component_cited_passages":comp_refs[biggest].bit_count(),
               "anchor_source_count_by_radius":{r:quantiles(v) for r,v in routes.items()},
               "anchor_incident_link_pages":quantiles(paths_needed),
               "anchors_benefiting_from_passage_lookup":sum(
                   a < b for a,b in zip(routes["any_links"],routes["any_links_and_source_lookup"]))}
    return summary, routes, paths_needed

def synthetic_test():
    sample = {
        "passages":[{"id":f"p{i}"} for i in range(6)],
        "nodes":[{"id":"a","citations":["p0"]},{"id":"b","citations":["p1"]},
                 {"id":"c","citations":["p2","p3"]},{"id":"d","citations":["p3","p4"]}],
        "links":[{"from":"b","to":"a","citations":["p2"]}],
    }
    summary, routes, pages = graph_audit(sample)
    assert summary["graph_cited_passages"] == 5
    assert (summary["weakly_connected_components"],summary["singleton_components"]) == (3,2)
    assert routes["0"] == [1,1,2,2]
    assert routes["1"] == [3,3,2,2] and routes["any_links"] == [3,3,2,2]
    assert routes["any_links_and_source_lookup"] == [5,5,3,3]
    assert pages == [1,1,0,0]


def independent_walk(data, anchor, max_hops=None, reverse_sources=False):
    """Follow tool-visible edges and source lookups using explicit sets."""
    cited_by_node = {node["id"]: set(node["citations"]) for node in data["nodes"]}
    incident = defaultdict(list)
    for link in data["links"]:
        start, end = link["from"], link["to"]
        incident[start].append((end, link["citations"]))
        incident[end].append((start, link["citations"]))
    citing_nodes = defaultdict(set)
    if reverse_sources:
        for node, citations in cited_by_node.items():
            for passage in citations:
                citing_nodes[passage].add(node)

    seen_nodes, seen_passages = {anchor}, set()
    queue = deque([(anchor, 0)])

    def offer(node, depth):
        if node not in seen_nodes:
            seen_nodes.add(node)
            queue.append((node, depth))

    while queue:
        node, depth = queue.popleft()
        added = set(cited_by_node[node])
        if max_hops is None or depth < max_hops:
            for other, citations in incident[node]:
                added.update(citations)
                offer(other, depth + 1)
        if reverse_sources:
            for passage in added - seen_passages:
                for other in citing_nodes[passage]:
                    offer(other, depth)
        seen_passages.update(added)
    return len(seen_passages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True,
                        help="frozen 20-history graph export directory")
    parser.add_argument("--output", type=Path, required=True,
                        help="new output file for the aggregate report")
    args = parser.parse_args()
    root, output = args.snapshot, args.output
    baseline_file = BASELINE
    synthetic_test()
    manifest_raw = read_regular(root / "manifest.json")
    assert sha256(manifest_raw).hexdigest() == SNAPSHOT_SHA
    manifest = json.loads(manifest_raw)
    baseline_raw = read_regular(baseline_file)
    baseline = json.loads(baseline_raw)
    assert baseline["snapshot_sha256"] == SNAPSHOT_SHA

    masks = {"all_links": set(), **{f"without_{role}": {role} for role in ROLES},
             "without_four_common_labels": set(ROLES), "node_citations_only": None}
    histories = {}
    pooled = {name: {view: [] for view in VIEWS} for name in masks}
    changes = {name: {view: [] for view in VIEWS} for name in masks}
    role_counts = Counter()
    checks = 0

    for entry in manifest["histories"]:
        history = entry["history"]
        data = json.loads(bound_file(root, entry["snapshot"]))
        assert data["id"] == history
        assert entry["counts"] == {key: len(data[key]) for key in ("passages", "nodes", "links")}
        counts = Counter(link["relation"] for link in data["links"])
        role_counts.update(counts)
        node_ids = [node["id"] for node in data["nodes"]]
        sample_indices = sorted({0, len(node_ids) // 2, len(node_ids) - 1})
        by_mask = {}
        for name, drop in masks.items():
            links = [] if drop is None else [x for x in data["links"] if x["relation"] not in drop]
            filtered = {**data, "links": links}
            summary, routes, _ = graph_audit(filtered)
            if name == "all_links":
                assert summary == baseline["history_counts"][history]
                full = routes
                denominator = summary["graph_cited_passages"]
            by_mask[name] = {key: summary[key] for key in (
                "graph_cited_passages", "stored_links", "weakly_connected_components",
                "largest_component_nodes", "largest_component_cited_passages")}
            for view in VIEWS:
                fraction = [value * 100.0 / denominator for value in routes[view]]
                delta = [(before - after) * 100.0 / denominator
                         for before, after in zip(full[view], routes[view], strict=True)]
                assert all(value >= 0 for value in delta)
                pooled[name][view].extend(fraction)
                changes[name][view].extend(delta)
                by_mask[name][view] = {
                    "median_percent_of_original_graph_cited_passages": round(statistics.median(fraction), 5),
                    "median_paired_loss_percentage_points": round(statistics.median(delta), 5),
                    "anchors_with_any_loss": sum(value > 0 for value in delta)}
                for index in sample_indices:
                    expected = independent_walk(
                        filtered, node_ids[index], 2 if view == "2" else None,
                        reverse_sources=view == "any_links_and_source_lookup")
                    assert routes[view][index] == expected, (history, name, view, index)
                    checks += 1
        histories[history] = {"nodes": len(node_ids), "original_graph_cited_passages": denominator,
                              "variants": by_mask}

    assert role_counts.total() == 15638
    assert {role: role_counts[role] for role in ROLES} == {
        "about": 7351, "precedes": 3293, "refines": 1429, "supersedes": 727}
    assert sum(entry["nodes"] for entry in histories.values()) == 11601

    def rounded_quantiles(values):
        return {key: round(value, 5) for key, value in quantiles(values).items()}

    variants = {}
    for name in masks:
        variants[name] = {
            "retained_links": sum(h["variants"][name]["stored_links"] for h in histories.values()),
            "passages_cited_anywhere_after_mask": sum(h["variants"][name]["graph_cited_passages"] for h in histories.values()),
            "weakly_connected_components_using_links": sum(h["variants"][name]["weakly_connected_components"] for h in histories.values()),
            "reach_by_view": {view: {
                "percent_of_original_graph_cited_passages": rounded_quantiles(pooled[name][view]),
                "within_anchor_loss_percentage_points": rounded_quantiles(changes[name][view]),
                "anchors_with_any_loss": sum(value > 0 for value in changes[name][view]),
            } for view in VIEWS},
        }
    assert all(rounded_quantiles(pooled["all_links"][view]) ==
               baseline["pooled_percent_of_graph_cited_passages_by_radius"][view] for view in VIEWS)
    assert read_regular(root / "manifest.json") == manifest_raw

    report = {
        "scope": "Offline reachability stress test on 20 frozen BEAM graphs. Each of 11,601 native nodes starts once. No model or observed trajectory was used.",
        "intervention": "Mask whole relationship rows with the stated exact label. Nodes, node citations and all remaining link citations stay fixed. Masking can remove an edge-only citation and remove a path. The report counts remaining globally cited passages separately.",
        "denominator": "Per anchor, the denominator is all passages cited by the original unmasked graph in its history. Global counts sum the within-history unique source records across all 20 histories.",
        "route_views": {"2": "up to two incident links in either direction, including their citations and endpoint citations",
                        "any_links": "any number of incident links in either direction",
                        "any_links_and_source_lookup": "any number of incident links and repeated nodes-for-passage lookups from known citations"},
        "offline_ceiling": "The test enumerates every page of eligible metadata. It describes reachable citation records. The actual agent must find the anchor, select tools, open the sources and read the passages under its context policy.",
        "snapshot_manifest_sha256": SNAPSHOT_SHA,
        "original_anchor_reach_sha256": sha256(baseline_raw).hexdigest(),
        "original_citations": 8144,
        "original_links": 15638,
        "original_anchor_nodes": 11601,
        "largest_exact_label_link_counts": {role: role_counts[role] for role in ROLES},
        "independent_set_walk_checks": checks,
        "variants": variants,
        "histories": histories,
    }
    with output.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, sort_keys=True)
        file.write("\n")


if __name__ == "__main__":
    main()
