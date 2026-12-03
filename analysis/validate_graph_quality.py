"""Validate explicit shape constraints on a projection of the native BEAM graph."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, SH, XSD


Q = Namespace("https://github.com/detasar/autoontology-replication/ontology-quality/")
INSTANCE = Namespace("urn:study-graph:")
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SHAPES = ROOT / "research/ontology-quality/graph-quality-shapes.ttl"

PROFILES = {
    "stored_edge": (
        "StoredEdge",
        ("StoredEdgeSource", "StoredEdgeTarget", "StoredEdgeScope", "StoredEdgeCitation"),
    ),
    "semantic_edge": ("SemanticEdge", ("SemanticEdgeSource", "SemanticEdgeTarget")),
    "about_edge": ("AboutEdge", ("AboutEdgeSource", "AboutEdgeTarget")),
    "statement_subject_count": ("Statement", ("StatementSubjectCount",)),
    "precedes_event_endpoints": ("PrecedesEdge", ("PrecedesEdgeSource", "PrecedesEdgeTarget")),
    "derived_precedes_strict_date": ("DerivedPrecedesEdge", ("DerivedPrecedesStart", "DerivedPrecedesEnd")),
}


def build_graph(source):
    graph = Graph()
    nodes = {row["id"]: (INSTANCE[f"node/{i}"], row) for i, row in enumerate(source["nodes"])}
    assert len(nodes) == len(source["nodes"])
    scopes = {k: INSTANCE[f"history/{i}"] for i, k in enumerate(
        sorted({n["scope"] for n in source["nodes"]} | {p["scope"] for p in source["source_coordinates"]})
    )}
    passages = {(row["scope"], row["position"]): INSTANCE[f"passage/{i}"]
                for i, row in enumerate(source["source_coordinates"])}
    assert len(passages) == len(source["source_coordinates"])
    for uri, row in nodes.values():
        graph.add((uri, RDF.type, Q.Node))
        inferred_class = Q.Object if row["kinds"] == ["object"] else Q.Statement
        graph.add((uri, RDF.type, inferred_class))
        graph.add((uri, Q.history, scopes[row["scope"]]))
        if "event" in row["kinds"]:
            graph.add((uri, RDF.type, Q.Event))
    for uri in passages.values():
        graph.add((uri, RDF.type, Q.IndexedPassage))

    for i, row in enumerate(source["edges"]):
        edge = INSTANCE[f"edge/{i}"]
        left, earlier = nodes.get(row["source_id"], (INSTANCE[f"missing/{i}/left"], None))
        right, later = nodes.get(row["target_id"], (INSTANCE[f"missing/{i}/right"], None))
        graph.add((edge, RDF.type, Q.StoredEdge))
        graph.add((edge, Q.source, left))
        graph.add((edge, Q.target, right))
        graph.add((edge, Q.role, Literal(row["role"])))
        graph.add((edge, Q.derived, Literal(row["derived"])))
        if later is not None:
            graph.add((edge, Q.targetHistory, scopes[later["scope"]]))
        for pos in row["citations"]:
            coordinate = (earlier["scope"], pos) if earlier else None
            passage = passages.get(coordinate, INSTANCE[f"missing/{i}/passage/{pos}"])
            graph.add((edge, Q.citation, passage))
        if row["type"] == "semantic":
            graph.add((edge, RDF.type, Q.SemanticEdge))
        if row["type"] == "knowledge" and row["role"] == "about":
            graph.add((edge, RDF.type, Q.AboutEdge))
            graph.add((left, Q.hasAboutEdge, edge))
        if row["type"] == "semantic" and row["role"] == "precedes":
            graph.add((edge, RDF.type, Q.PrecedesEdge))
            if row["derived"]:
                graph.add((edge, RDF.type, Q.DerivedPrecedesEdge))
                for prop, side in ((Q.earlierDate, earlier), (Q.laterDate, later)):
                    if side and side.get("date"):
                        graph.add((edge, prop, Literal(side["date"], datatype=XSD.date)))
    return graph


def count_shapes(graph, shapes):
    conforms, results, _ = validate(graph, shacl_graph=shapes, inference="none", advanced=False)
    by_constraint = defaultdict(set)
    for result in results.subjects(RDF.type, SH.ValidationResult):
        focus = results.value(result, SH.focusNode, any=False)
        constraint = results.value(result, SH.sourceShape, any=False)
        by_constraint[constraint].add(focus)

    profile = {}
    seen = set()
    for title, (rdf_class, constraints) in PROFILES.items():
        eligible = set(graph.subjects(RDF.type, Q[rdf_class]))
        scoped_failures = {name: by_constraint[Q[name]] for name in constraints}
        failures = set().union(*scoped_failures.values())
        assert failures <= eligible
        seen.update(Q[name] for name in constraints)
        profile[title] = {
            "eligible_focus_nodes": len(eligible),
            "conforming_focus_nodes": len(eligible - failures),
            "nonconforming_focus_nodes": len(failures),
            "nonconforming_focus_nodes_by_property_shape": {
                name: len(nodes) for name, nodes in scoped_failures.items()
            },
        }
    assert set(by_constraint) <= seen
    assert conforms == all(not row["nonconforming_focus_nodes"] for row in profile.values())
    return profile


def check_fixtures(shapes):
    def node(key, kinds, date=None, scope="fixture"):
        return {"id": key, "scope": scope, "kinds": kinds, "date": date}

    def edge(left, right, role, layer="semantic", derived=False, citations=(0,)):
        return {"source_id": left, "target_id": right, "type": layer, "role": role,
                "derived": derived, "citations": list(citations)}

    earlier = node("earlier", ["event"], "2024-01-01")
    later = node("later", ["event"], "2024-01-02")
    thing = node("thing", ["object"])
    other = node("other", ["object"], scope="elsewhere")
    date_relation = edge("earlier", "later", "precedes", derived=True)
    about = edge("earlier", "thing", "about", layer="knowledge")

    fixture = {
        "nodes": [earlier, later, thing, other],
        "edges": [date_relation, about],
        "source_coordinates": [{"scope": "fixture", "position": 0}],
    }
    correct = count_shapes(build_graph(fixture), shapes)
    assert all(r["nonconforming_focus_nodes"] == 0 for r in correct.values())
    erroneous = {**fixture, "edges": [
        date_relation,
        about,
        edge("later", "earlier", "precedes", derived=True),
        edge("thing", "later", "precedes", citations=(9,)),
        edge("earlier", "other", "about", layer="knowledge"),
    ]}
    failed = count_shapes(build_graph(erroneous), shapes)
    assert {name: row["nonconforming_focus_nodes"] for name, row in failed.items()} == {
        "stored_edge": 2, "semantic_edge": 1, "about_edge": 0,
        "statement_subject_count": 1, "precedes_event_endpoints": 1,
        "derived_precedes_strict_date": 1,
    }


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def source_summary(source, graph):
    nodes, edges = source["nodes"], source["edges"]
    summaries = defaultdict(Counter)
    owner_scopes = {}
    for i, row in enumerate(nodes):
        scope = row["scope"]
        owner_scopes[INSTANCE[f"node/{i}"]] = scope
        counts = summaries[scope]
        is_object = row["kinds"] == ["object"]
        is_event = "event" in row["kinds"]
        counts["objects" if is_object else "statements"] += 1
        counts["event_tagged_nodes"] += is_event
        counts["dated_nodes"] += bool(row["date"])
        counts["dated_event_tagged_nodes"] += is_event and bool(row["date"])
    subjects = set(graph.subjects(Q.hasAboutEdge, None))
    for node in subjects:
        if node in owner_scopes:
            summaries[owner_scopes[node]]["nodes_with_subject_link"] += 1
    dated = {row["id"] for row in nodes if row["date"]}
    date_observability = Counter(
        "both_dates_available"
        if row["source_id"] in dated and row["target_id"] in dated
        else "at_least_one_date_missing"
        for row in edges if row["type"] == "semantic" and row["role"] == "precedes"
    )
    totals = Counter()
    for summary in summaries.values():
        totals.update(summary)
    return {
        "history_count": len(summaries),
        "native_rows": {key: len(rows) for key, rows in source.items()},
        "totals": dict(totals),
        "histories_without_subject_links": sum(c["nodes_with_subject_link"] == 0 for c in summaries.values()),
        "histories_without_object_nodes": sum(c["objects"] == 0 for c in summaries.values()),
        "date_observability": dict(date_observability),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--projection", type=Path, required=True)
    parser.add_argument("--shapes", type=Path, default=DEFAULT_SHAPES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    shapes = Graph().parse(args.shapes, format="turtle")
    check_fixtures(shapes)
    source = json.loads(args.projection.read_bytes())
    graph = build_graph(source)
    canonical = json.dumps(source, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    result = {
        "method": "W3C SHACL Core on a record-preserving RDF projection. Each native active edge is a distinct focus record; graph semantics use native row kinds and exclude the unrelated role.",
        "scope": "Shape denominators are focus records targeted by the named constraint profile. Property failures can share a focus record. This check assesses explicit graph structure. Source entailment and reachability use separate audits.",
        "projection_sha256": sha256(canonical).hexdigest(),
        "shapes_sha256": digest(args.shapes),
        "tools": {name: version(name) for name in ("pyshacl", "rdflib")},
        "known_positive_and_negative_controls_passed": True,
        **source_summary(source, graph),
        "profiles": count_shapes(graph, shapes),
    }
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, sort_keys=True)
        file.write("\n")
    print(json.dumps({key: result[key] for key in ("native_rows", "history_count", "totals", "profiles")}, sort_keys=True))


if __name__ == "__main__":
    main()
