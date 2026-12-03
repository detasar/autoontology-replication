"""Replay the native citation selection rule without searching or running a model."""

import argparse
import json
from pathlib import Path

from auto_ontology.conversations.semantic.paths import path_rows
from auto_ontology.retrieval.conversation.semantic_search import _node_spans


def replay(record):
    def node(identifier, positions):
        return {
            "id": identifier,
            "conversation_id": record["history"],
            "type": "object",
            "turn_indexes": positions,
        }

    endpoints = [
        node("paper", record["source_packets"]),
        node("dates", record["target_packets"]),
    ]
    relation = {
        "source_id": "paper", "target_id": "dates",
        "type": record["type"], "role": record["role"],
        "turn_indexes": record["edge_packets"],
    }
    path, = path_rows(endpoints, [relation])

    def select(nodes):
        spans = _node_spans(nodes, widen=0, limit=6)
        assert all(start == end for _, start, end in spans)
        return [start for _, start, _ in spans]

    selected_from_endpoints = select(endpoints)
    selected_with_another_match = select([*endpoints, node("other", record["edge_only"])])
    direct_nodes = [node(f"direct-{position}", [position]) for position in range(6)]
    selected_if_direct_nodes_fill_cap = select([*direct_nodes, *endpoints])

    assert path["turn_indexes"] == record["indexed_path_packets"]
    assert set(path["turn_indexes"]) - set(selected_from_endpoints) == set(record["edge_only"])
    assert set(selected_with_another_match) == set(path["turn_indexes"])
    assert selected_if_direct_nodes_fill_cap == list(range(6))
    return {
        "history": record["history"],
        "path_index_positions": path["turn_indexes"],
        "endpoint_only_candidates": selected_from_endpoints,
        "candidates_with_another_match": selected_with_another_match,
        "synthetic_direct_first_control": selected_if_direct_nodes_fill_cap,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    example = json.loads(parser.parse_args().evidence.read_text())
    print(json.dumps(replay(example), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
