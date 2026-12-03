"""Exercise the real NVIDIA adjudication and SQL writer with synthetic responses."""

import contextlib
import json
import sys
from unittest.mock import Mock, patch

import httpx
from sqlalchemy.dialects import postgresql

from aobench import local_inference
from auto_ontology.conversations.semantic import paths, pipeline, store
from auto_ontology.dal import schema
from auto_ontology.utils import llm_invoke


PROFILE = local_inference.LocalProfile(
    "aobench-gpt-oss:local-pilot",
    "sha256:107fa291b399e9d4da203f8e797628cd5b71dc2968ec389fef999d664641cc68",
    family="gpt-oss",
)
ROLES = ["supersedes", "contradicts", "precedes", "refines", "unrelated"]


def forbid_sockets(event, _args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.bind"}:
        raise AssertionError("The synthetic check forbids sockets")


def synthetic_node(identifier, position):
    return {
        "id": identifier, "name": f"Synthetic node {identifier}",
        "kinds": ["fact"], "description": "Synthetic fact",
        "turn_indexes": [position], "vector": [1.0, 0.0],
    }


def run(response):
    nodes = [synthetic_node("A", 1), synthetic_node("B", 2)]
    request_schemas = []
    ledger = pipeline._Ledger("fixture")
    receipts = Mock()
    database = Mock()

    def respond(_transport, request):
        payload = json.loads(request.content)
        format_ = payload["response_format"]
        wire = format_["json_schema"]
        assert format_["type"] == "json_schema"
        assert wire["name"] == "PairVerdict" and wire["strict"] is True
        assert payload["model"] == PROFILE.model and payload["reasoning_effort"] == "low"
        assert "unrelated -- no useful relation" in payload["messages"][-1]["content"]
        properties = wire["schema"]["properties"]
        assert properties["role"]["enum"] == ROLES
        assert {"type": "null"} in properties["source"]["anyOf"]
        request_schemas.append({"roles": ROLES, "source": properties["source"]["anyOf"]})
        fake = {
            "id": "mock", "object": "chat.completion", "created": 0, "model": PROFILE.model,
            "choices": [{
                "index": 0, "finish_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps(response)},
            }],
        }
        return httpx.Response(200, json=fake, request=request)

    # Replace only external endpoints. Native schema, decoding and write construction run.
    with (
        patch.object(local_inference, "verify_profile", return_value=PROFILE),
        patch.object(httpx.HTTPTransport, "handle_request", new=respond),
        patch.object(store, "write_transaction", new=contextlib.nullcontext),
        patch.object(store, "store", return_value=database),
        patch.object(llm_invoke, "RETRY_MAX_ATTEMPTS", 1),
        patch.object(llm_invoke, "_reasoning_fallback_client", return_value=None),
    ):
        chat = local_inference.make_chat(PROFILE, receipts, 2048)
        with patch.object(llm_invoke, "get_llm_client", return_value=chat):
            _, active = pipeline._write_semantic_edges(
                nodes, nodes, {}, ledger, check=False, relate=True,
            )

    wire_schema, = request_schemas
    rows = []
    for call in database.query_write.call_args_list:
        statement, = call.args
        assert statement.table is schema.conversation_edge
        rows.append(statement.compile(dialect=postgresql.dialect()).params)
    return {
        "active_relations": active,
        "indexed_paths": len(paths.path_rows(nodes, rows)),
        "generated_insert_rows": [
            {key: row[key] for key in ("source_id", "target_id", "type", "role", "derived")}
            for row in rows
        ],
        "response_schema": wire_schema,
        "native_ledger": ledger._rows[-1][-1],
        "receipt_statuses": [call.kwargs["status"] for call in receipts.emit.call_args_list],
    }


def main():
    sys.addaudithook(forbid_sockets)
    findings = {
        "unrelated_with_json_null": run({"role": "unrelated", "source": None, "reason": "Separate facts."}),
        "refines_with_source_b": run({"role": "refines", "source": "B", "reason": "Synthetic detail."}),
        "refines_with_json_null": run({"role": "refines", "source": None, "reason": "Synthetic detail."}),
        "unrelated_with_string_null": run({"role": "unrelated", "source": "null", "reason": "Invalid type."}),
    }
    rejected = findings["unrelated_with_string_null"]
    assert rejected["generated_insert_rows"] == [] and rejected["receipt_statuses"][-1] == "failed"
    negative = findings["unrelated_with_json_null"]
    edge, = negative["generated_insert_rows"]
    assert edge["role"] == "unrelated" and negative["active_relations"] == negative["indexed_paths"] == 0
    for case, source, target in (("refines_with_source_b", "B", "A"), ("refines_with_json_null", "A", "B")):
        result = findings[case]
        edge, = result["generated_insert_rows"]
        assert edge["role"] == "refines" and (edge["source_id"], edge["target_id"]) == (source, target)
        assert result["active_relations"] == result["indexed_paths"] == 1
    print(json.dumps(findings, sort_keys=True))


if __name__ == "__main__":
    main()
