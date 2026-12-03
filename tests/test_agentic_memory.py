"""Offline qualification of the controller with scripted model decisions."""
from copy import deepcopy
import json
import math
import os
import tempfile
import unittest
from unittest.mock import patch

from aobench.agentic_memory import (CONTEXT_CHARS, ContextError, History, TEXT_PAGE_CHARS,
                                    paired_episodes, run_episodes)


def fixture():
    return {
        "id": "h1",
        "passages": [dict(id=f"p{i}", history="h1", text=f"PRIVATE BODY {i}",
                          role="user", timestamp=f"2026-01-{i + 1:02}", vector=[1, 0])
                     for i in range(9)],
        "nodes": [dict(id=f"n{i}", history="h1", label=f"native {i}", type="fact",
                       text=f"native statement {i}", vector=[1, 0], citations=[f"p{i}"])
                  for i in range(7)],
        "links": [dict(id=f"e{i}", history="h1", **{"from": "n0", "to": f"n{i + 1}"},
                       relation="supports" if i < 5 else "other", citations=["p8"])
                  for i in range(6)],
    }


def action(op, **fields):
    if op == "open":
        fields.setdefault("page", 0)
    return {"history": "h1", "op": op, **fields}


def pair(embed=lambda text: [1, 0], data=None, pair_id="q"):
    return paired_episodes(History(data or fixture(), dimension=2), "question", embed,
                           pair_id=pair_id)


class HistoryTests(unittest.TestCase):
    def test_invalid_snapshots(self):
        variants = []
        for vector in ([1], [0, 0], [float("nan"), 1], [float("inf"), 1],
                       [True, 1], ["1", 0], [10 ** 1000, 0]):
            data = fixture()
            data["passages"][0]["vector"] = vector
            variants.append(data)
        for kind in ("passages", "nodes", "links"):
            data = fixture()
            data[kind].append(deepcopy(data[kind][0]))
            variants.append(data)
            data = fixture()
            data[kind][0]["history"] = "h2"
            variants.append(data)
        for kind in ("nodes", "links"):
            for citations in (["h2:p0"], ["absent"], ["p0", "p0"], [{"id": "p0"}]):
                data = fixture()
                data[kind][0]["citations"] = citations
                variants.append(data)
        data = fixture()
        data["links"][0]["to"] = "foreign-node"
        variants.append(data)
        data = fixture()
        data["nodes"][0]["vector"] = [1, float("nan")]
        variants.append(data)
        for data in variants:
            with self.subTest(data=data), self.assertRaises(ValueError):
                History(data, dimension=2)
        with self.assertRaises(ValueError):
            History(fixture())  # production dimension is 768

    def test_copy_and_finite_extreme_vectors(self):
        data = fixture()
        data["passages"][0]["vector"] = [1e308, 1e308]
        history = History(data, dimension=2)
        data["passages"][0]["text"] = "mutated"
        self.assertEqual(history._passage("p0")["text"], "PRIVATE BODY 0")


class ToolTests(unittest.TestCase):
    def test_single_common_rank_equal_seed_contents_and_format(self):
        calls = []
        with patch.object(History, "_rank", autospec=True, wraps=None) as rank:
            rank.return_value = [(f"p{i}", 1) for i in range(9)]
            vector, graph = pair(lambda text: calls.append(text) or [1, 0])
            self.assertEqual(rank.call_count, 1)
        self.assertEqual(calls, ["question"])
        seeds = vector.trace[0]["passages"]
        self.assertEqual(seeds, graph.trace[0]["passages"])
        self.assertEqual([p["id"] for p in seeds], ["p0", "p1", "p2", "p3"])
        for episode in (vector, graph):
            request = episode.request()
            self.assertEqual(request["seed_candidates"], seeds)
            self.assertEqual(request["seen_passages"], ["p0", "p1", "p2", "p3"])
            self.assertEqual(request["opened_passages"], [])
            self.assertNotIn("PRIVATE BODY", json.dumps(request))
            opened = episode.step(action("open", passage_id="p0"))
            self.assertEqual({k: v for k, v in opened["passage"].items() if k != "text"}, seeds[0])
            self.assertEqual(episode.opened_passages, set())
            self.assertEqual(episode.request()["opened_passages"], ["p0"])

    def test_vector_reformulation_paging_and_stable_ties(self):
        calls = []
        vector, _ = pair(lambda text: calls.append(text) or ([0, 1] if text == "new query" else [1, 0]))
        first = vector.step(action("search", query="new query", page=0))
        second = vector.step(action("search", query="new query", page=1))
        last = vector.step(action("search", query="new query", page=2))
        self.assertEqual([x["id"] for x in first["items"]], ["p0", "p1", "p2", "p3"])
        self.assertEqual([x["id"] for x in second["items"]], ["p4", "p5", "p6", "p7"])
        self.assertEqual(last["next_page"], None)
        self.assertEqual(len(last["items"]), 1)
        self.assertEqual(calls, ["question", "new query", "new query", "new query"])
        self.assertNotIn("PRIVATE BODY", json.dumps([first, second, last]))
        self.assertNotIn("p8", vector.opened_passages)
        self.assertIn("p8", vector.seen_passages)
        vector.step(action("expand", passage_id="p8", page=1))
        self.assertEqual(len(calls), 4)  # stored passage vector, no embedding call
        self.assertEqual(vector.step(action("open", passage_id="p8"))["passage"]["text"], "PRIVATE BODY 8")
        data = fixture()
        data["passages"].reverse()
        reversed_vector, _ = pair(data=data)
        self.assertEqual([x["id"] for x in reversed_vector.trace[0]["passages"]],
                         ["p0", "p1", "p2", "p3"])

    def test_cosine_scores_query_direction_and_expansion_order(self):
        data = fixture()
        vectors = [[10, 0], [0, 3], [3, 4], [-2, 1], [1, -2],
                   [-7, -4], [2, 2], [1, 9], [8, 1]]
        for kind in ("passages", "nodes"):
            for row, value in zip(data[kind], vectors):
                row["vector"] = value
        calls = []
        def embed(text):
            calls.append(text)
            return [0, 11] if text == "vertical" else [7, 0]
        vector, graph = pair(embed, data=data)
        self.assertEqual([row["id"] for row in vector.seed_candidates], ["p0", "p8", "p6", "p2"])

        def check(episode, op, expected, query_vector, **fields):
            rows = []
            for page in range(math.ceil(len(expected) / 4)):
                response = episode.step(action(op, page=page, **fields))
                rows.extend(response["items"])
                self.assertEqual(response["next_page"], page + 1 if (page + 1) * 4 < len(expected) else None)
            self.assertEqual([row["id"] for row in rows], expected)
            for row in rows:
                stored = vectors[int(row["id"][1:])]
                numerator = sum(a * b for a, b in zip(query_vector, stored))
                denominator = math.sqrt(sum(x*x for x in query_vector) * sum(x*x for x in stored))
                self.assertAlmostEqual(row["score"], numerator / denominator, places=14)
            self.assertTrue(all(a["score"] > b["score"] for a, b in zip(rows, rows[1:])))
            return rows

        horizontal = check(vector, "search", ["p0", "p8", "p6", "p2", "p4", "p7", "p1", "p5", "p3"],
                           [7, 0], query="horizontal")
        vertical = check(vector, "search", ["p1", "p7", "p2", "p6", "p3", "p8", "p0", "p5", "p4"],
                         [0, 11], query="vertical")
        before = len(calls)
        expanded = check(vector, "expand", ["p2", "p6", "p7", "p1", "p8", "p0", "p3", "p4", "p5"],
                         [3, 4], passage_id="p2")
        self.assertEqual(len(calls), before)
        self.assertGreater(horizontal[0]["score"], 0)
        self.assertLess(vertical[-1]["score"], 0)
        self.assertEqual(expanded[0]["id"], "p2")
        check(graph, "node_search", ["n0", "n6", "n2", "n4", "n1", "n5", "n3"],
              [7, 0], query="horizontal")
        check(graph, "node_search", ["n1", "n2", "n6", "n3", "n0", "n5", "n4"],
              [0, 11], query="vertical")
        self.assertEqual(vector.opened_passages, set())
        self.assertEqual(graph.opened_passages, set())

    def test_refusals_and_no_unread_source_disclosure(self):
        vector, graph = pair()
        cases = [(vector, action("node_search", query="anchor", page=0)),
                 (graph, action("search", query="text", page=0)),
                 (graph, action("expand", passage_id="p0", page=0)),
                 (vector, action("open", passage_id="p8")),
                 (graph, action("links", node_id="n0", direction="out", relation=None, page=0)),
                 (vector, {"history": "h2", "op": "open", "passage_id": "p0", "page": 0}),
                 (vector, action("open", passage_id="h2:p0")),
                 (graph, action("exec", text="print('no')"))]
        for episode, decision in cases:
            with self.subTest(decision=decision):
                self.assertEqual(episode.step(decision)["status"], "invalid_operation")
                self.assertEqual(episode.status, "active")
        self.assertEqual(vector.opened_passages, set())

    def test_graph_edge_only_target_and_filters(self):
        _, graph = pair()
        found = graph.step(action("nodes_for_passage", passage_id="p0", page=0))
        self.assertEqual([x["id"] for x in found["items"]], ["n0"])
        self.assertNotIn("p8", graph.seen_passages)
        links = graph.step(action("links", node_id="n0", direction="out", relation="supports", page=0))
        self.assertEqual(links["next_page"], 1)
        edge = links["items"][0]
        self.assertEqual(edge["link_citations"], ["p8"])
        self.assertEqual(edge["endpoints"]["from"]["citations"], ["p0"])
        self.assertEqual(edge["endpoints"]["to"]["citations"], ["p1"])
        self.assertNotIn("PRIVATE BODY", json.dumps(links))
        self.assertIn("p8", graph.seen_passages)
        self.assertNotIn("p8", graph.opened_passages)
        page = graph.step(action("links", node_id="n0", direction="out", relation="supports", page=1))
        self.assertEqual([x["id"] for x in page["items"]], ["e4"])
        self.assertIsNone(page["next_page"])
        self.assertEqual(graph.step(action("links", node_id="n0", direction="in", relation=None, page=0))["items"], [])
        inbound = graph.step(action("links", node_id="n1", direction="in", relation=None, page=0))
        self.assertEqual(inbound["items"][0]["id"], "e0")
        opened = graph.step(action("open", passage_id="p8"))
        self.assertEqual(opened["passage"]["text"], "PRIVATE BODY 8")
        graph.step(action("answer", text="target", citations=["p8"]))
        self.assertEqual(graph.status, "answered")

    def test_node_search_has_four_item_pages(self):
        _, graph = pair()
        one = graph.step(action("node_search", query="anchor", page=0))
        two = graph.step(action("node_search", query="anchor", page=1))
        self.assertEqual([x["id"] for x in one["items"]], ["n0", "n1", "n2", "n3"])
        self.assertEqual([x["id"] for x in two["items"]], ["n4", "n5", "n6"])
        self.assertNotIn("PRIVATE BODY", json.dumps([one, two]))

    def test_explicit_poor_answer_is_verbatim_and_terminal(self):
        vector, _ = pair()
        result = vector.step(action("answer", text="  bad answer  ", citations=["p8", "h2:p0"]))
        self.assertEqual(vector.answer, {"text": "  bad answer  ", "citations": ["p8", "h2:p0"]})
        self.assertEqual(result["unopened_citations"], ["p8", "h2:p0"])
        self.assertEqual(result["unknown_citations"], ["h2:p0"])
        self.assertEqual(vector.status, "answered")
        with self.assertRaises(ValueError):
            vector.step(action("open", passage_id="p0"))


class SchedulerTests(unittest.TestCase):
    def test_long_repeated_actions_natural_stop_interleaved(self):
        vector, graph = pair()
        calls, events = [], []
        counts = {vector.id: 0, graph.id: 0}

        def decide(request):
            name = request["episode"]
            calls.append(name)
            counts[name] += 1
            self.assertLessEqual(len(request["context"]), 12000)
            if name == vector.id and counts[name] == 2:
                return action("insufficient", text="No support")
            if name == graph.id and counts[name] == 27:
                self.assertIn("p0", request["seen_passages"])
                return action("answer", text="Done", citations=["p0"])
            return action("open", passage_id="p0")

        run_episodes([vector, graph], decide, events.append)
        self.assertEqual(calls[:4], [vector.id, graph.id, vector.id, graph.id])
        self.assertEqual(calls[4:], [graph.id] * 25)
        self.assertEqual(graph.decisions, 27)
        self.assertEqual(vector.status, "insufficient")
        self.assertEqual(graph.status, "answered")
        self.assertEqual(len(events), len(vector.trace) + len(graph.trace))
        self.assertEqual([x["kind"] for x in events[:2]], ["seed", "seed"])
        self.assertEqual([x for x in events if x["episode"] == graph.id], graph.trace)

    def test_window_rollover_full_trace_and_reopening(self):
        data = fixture()
        # Escapes stress the JSON budget as well as both ends of the source.
        text = "START" + ('\x00"\\\nΩ\u2028' * 1800) + "END"
        data["passages"][1]["text"] = text
        vector, graph = pair(data=data)
        requests, events = {}, []
        total = math.ceil(len(text) / TEXT_PAGE_CHARS)
        for episode in (vector, graph):
            requests[episode.id] = []

        def decide(request):
            saved = requests[request["episode"]]
            saved.append(deepcopy(request))
            lines = [json.loads(line) for line in request["context"].split("\n") if line]
            self.assertLessEqual(len(request["context"]), 12000)
            self.assertTrue(lines)
            self.assertEqual(request["seed_candidates"], vector.seed_candidates)
            self.assertEqual(len(request["seed_candidates"]), 4)
            count = len(saved)
            if count == 1:
                self.assertEqual(lines[0]["kind"], "seed")
                self.assertEqual(request["opened_pages"], {})
                self.assertEqual(request["opened_passages"], [])
            elif count <= total + 1:
                previous = count - 2
                event = lines[-1]
                self.assertEqual(event["action"], action("open", passage_id="p1", page=previous))
                response = event["response"]
                start = previous * TEXT_PAGE_CHARS
                end = min(start + TEXT_PAGE_CHARS, len(text))
                self.assertEqual((response["start"], response["end"]), (start, end))
                self.assertEqual(response["passage"]["text"], text[start:end])
                self.assertEqual(response["total_chars"], len(text))
                self.assertEqual(response["next_page"], previous + 1 if previous + 1 < total else None)
                self.assertEqual(request["opened_pages"]["p1"], list(range(previous + 1)))
                self.assertEqual("p1" in request["opened_passages"], previous + 1 == total)
            if count <= total:
                return action("open", passage_id="p1", page=count - 1)
            if count == total + 1:
                self.assertNotEqual(lines[0]["kind"], "seed")
                self.assertIn("p0", request["seen_passages"])
                return action("open", passage_id="p0")
            self.assertEqual(lines[-1]["response"]["passage"]["text"], "PRIVATE BODY 0")
            self.assertIn("p0", request["opened_passages"])
            return action("insufficient", text="unknown")

        run_episodes([vector, graph], decide, events.append)
        for episode in (vector, graph):
            self.assertEqual(episode.status, "insufficient")
            pages = [e["response"]["passage"]["text"] for e in episode.trace
                     if e["kind"] == "action" and e["action"]["op"] == "open"
                     and e["action"]["passage_id"] == "p1"]
            self.assertEqual("".join(pages), text)
            self.assertEqual([e for e in events if e["episode"] == episode.id], episode.trace)
        # The projection is identical except for episode/arm identity.
        for left, right in zip(requests[vector.id], requests[graph.id]):
            def neutral(request):
                return [{k: v for k, v in json.loads(line).items() if k not in ("episode", "arm")}
                        for line in request["context"].split("\n") if line]
            self.assertEqual(neutral(left), neutral(right))

    def test_unpaged_oversized_record_is_context_error_in_both_arms(self):
        data = fixture()
        data["nodes"][0]["text"] = "untrusted" * 2000
        vector, graph = pair(data=data)
        events = []
        def decide(request):
            if request["arm"] == "graph":
                return action("node_search", query="q", page=0)
            return action("search", query="untrusted" * 2000, page=0)
        run_episodes([vector, graph], decide, events.append)
        for episode in (vector, graph):
            self.assertEqual(episode.status, "context_error")
            self.assertIsNone(episode.answer)
            self.assertEqual(episode.trace[-1]["status"], "context_error")
            self.assertEqual(episode.trace[-1]["exception_type"], "ContextError")
            self.assertEqual(episode.seen_passages, {"p0", "p1", "p2", "p3"})
            self.assertEqual(episode.seen_nodes, set())
            self.assertEqual(episode.opened_pages, {})
            for line in episode.context.split("\n"):
                if not line:
                    continue
                self.assertIn(json.loads(line), episode.trace)
        self.assertEqual(len(events), 4)

    def test_oversized_terminal_action_rolls_back_before_failure_is_published(self):
        for op in ("answer", "insufficient"):
            for episode in pair():
                with self.subTest(op=op, arm=episode.arm):
                    fields = {"text": "x" * CONTEXT_CHARS}
                    if op == "answer":
                        fields["citations"] = ["p0"]
                    decision = action(op, **fields)
                    before_trace = deepcopy(episode.trace)
                    before_context = episode.context
                    with self.assertRaises(ContextError):
                        episode.step(decision)
                    self.assertEqual(episode.status, "active")
                    self.assertIsNone(episode.answer)
                    self.assertEqual(episode.trace, before_trace)
                    self.assertEqual(episode.context, before_context)

                    events = []
                    returned = run_episodes([episode], lambda request: decision, events.append)
                    self.assertEqual(returned, [episode])
                    self.assertEqual(returned[0].status, "context_error")
                    self.assertIsNone(returned[0].answer)
                    self.assertEqual(events, episode.trace)
                    self.assertEqual([event["kind"] for event in events], ["seed", "failure"])
                    self.assertEqual(events[-1]["status"], episode.status)
                    self.assertEqual(events[-1]["exception_type"], "ContextError")
                    self.assertEqual(episode.operational_errors[-1]["status"], episode.status)

    def test_undelivered_or_invalid_pages_are_not_credited(self):
        data = fixture()
        data["passages"][0]["text"] = "a" * (TEXT_PAGE_CHARS + 1)
        vector, _ = pair(data=data)
        vector.step(action("open", passage_id="p0", page=1))
        self.assertEqual(vector.opened_pages, {})
        self.assertEqual(vector.request()["opened_pages"], {"p0": [1]})
        self.assertNotIn("p0", vector.opened_passages)
        response = vector.step(action("open", passage_id="p0", page=2))
        self.assertEqual(response["status"], "invalid_operation")
        vector.step(action("open", passage_id="p0", page=0))
        self.assertIn("p0", vector.request()["opened_passages"])
        self.assertEqual(vector.opened_pages["p0"], {0, 1})

    def test_transport_and_malformed_are_separate_without_answer(self):
        vector, graph = pair()
        events = []

        def decide(request):
            if request["arm"] == "vector":
                raise ConnectionError("transport unavailable")
            return action("open", passage_id=["p0"])

        with patch("socket.socket", side_effect=AssertionError("offline only")):
            run_episodes([vector, graph], decide, events.append)
        self.assertEqual(vector.status, "decision_error")
        self.assertEqual(graph.status, "malformed_decision")
        self.assertIsNone(vector.answer)
        self.assertIsNone(graph.answer)
        self.assertEqual(events[-2]["exception_type"], "ConnectionError")
        self.assertEqual(events[-1]["exception_type"], "MalformedDecision")

    def test_missing_arguments_are_not_defaulted(self):
        for decision in ({"history": "h1", "op": "open", "passage_id": "p0"},
                         action("open", passage_id="p0", page=-1),
                         action("search", query="q"), "answer: guessed", None,
                         action("answer", text="guess", citations="p0"),
                         action("search", query="q", page=True)):
            vector, _ = pair()
            run_episodes([vector], lambda request: decision, lambda event: None)
            self.assertEqual(vector.status, "malformed_decision")
            self.assertIsNone(vector.answer)

    def test_tool_and_writer_exceptions(self):
        vector, _ = pair()
        vector.embed = lambda text: [float("nan"), 1]
        run_episodes([vector], lambda request: action("search", query="q", page=0), lambda event: None)
        self.assertEqual(vector.status, "tool_error")
        self.assertIsNone(vector.answer)
        vector, _ = pair()

        def broken_writer(event):
            raise OSError("disk unavailable")

        run_episodes([vector], lambda request: self.fail("writer failed before decision"), broken_writer)
        self.assertEqual(vector.status, "writer_error")
        self.assertEqual(vector.decisions, 0)
        self.assertIsNone(vector.answer)

    def test_writer_failure_preserves_an_explicit_submission(self):
        vector, _ = pair()

        def writer(event):
            if event["kind"] == "action":
                raise OSError("disk full after decision")

        run_episodes([vector], lambda request: action("answer", text="verbatim", citations=["p8"]), writer)
        self.assertEqual(vector.status, "answered")
        self.assertEqual(vector.answer["text"], "verbatim")
        self.assertEqual(vector.operational_errors[-1]["status"], "writer_error")
        self.assertEqual(vector.trace[-1]["kind"], "failure")

    def test_interrupt_published_for_all_active_preserving_completed(self):
        for trigger in ("decision", "writer"):
            for broken_arm in (None, "vector", "graph"):
                with self.subTest(trigger=trigger, broken_arm=broken_arm):
                    vector, graph = pair()
                    done, _ = pair(pair_id="completed")
                    events = []
                    def decide(request):
                        if request["episode"] == done.id:
                            return action("answer", text="delivered", citations=[])
                        if trigger == "decision":
                            raise KeyboardInterrupt("operator")
                        return action("open", passage_id="p0")
                    interrupted = False
                    def writer(event):
                        nonlocal interrupted
                        if (trigger == "writer" and not interrupted and event["episode"] == vector.id
                                and event["kind"] == "action"):
                            interrupted = True
                            raise KeyboardInterrupt("operator")
                        if event.get("status") == "interrupted" and event["arm"] == broken_arm:
                            raise OSError("interruption sink failed")
                        events.append(event)
                    with self.assertRaisesRegex(KeyboardInterrupt, "operator"):
                        run_episodes([done, vector, graph], decide, writer)
                    self.assertEqual(done.status, "answered")
                    self.assertEqual(done.answer["text"], "delivered")
                    self.assertTrue(any(e["episode"] == done.id and e["kind"] == "action" for e in events))
                    self.assertFalse(any(e["episode"] == done.id and e.get("status") == "interrupted" for e in events))
                    for episode in (vector, graph):
                        self.assertEqual(episode.status, "interrupted")
                        self.assertIsNone(episode.answer)
                        failures = [e for e in events if e["episode"] == episode.id
                                    and e.get("status") == "interrupted"]
                        self.assertEqual(len(failures), 0 if episode.arm == broken_arm else 1)
                        self.assertTrue(any(e.get("status") == "interrupted" for e in episode.trace))
                        if episode.arm == broken_arm:
                            self.assertEqual(episode.operational_errors[-1]["status"], "writer_error")
                            self.assertEqual(episode.operational_errors[-1]["exception_type"], "OSError")

    def test_interrupt_replays_unacknowledged_event_without_changing_stop(self):
        for decision, status in ((action("answer", text="verbatim", citations=["p8"]), "answered"),
                                 (action("insufficient", text="no evidence"), "insufficient"),
                                 (action("open", passage_id="p0"), "interrupted")):
            for accepted_before_interrupt in (False, True):
                with self.subTest(status=status, accepted=accepted_before_interrupt):
                    vector, graph = pair()
                    accepted, attempts = {}, []
                    interrupted = False
                    with tempfile.TemporaryFile() as sink:
                        def writer(event):
                            nonlocal interrupted
                            key = (event["episode"], event["index"])
                            data = (json.dumps(event, sort_keys=True, ensure_ascii=False,
                                               allow_nan=False) + "\n").encode("utf-8")
                            target = event["episode"] == vector.id and event["kind"] == "action"
                            if target:
                                attempts.append(data)
                            first = target and not interrupted
                            if first:
                                interrupted = True
                                if not accepted_before_interrupt:
                                    raise KeyboardInterrupt("before fsync")
                            if key in accepted:
                                self.assertEqual(accepted[key], data)
                            else:
                                sink.write(data)
                                sink.flush()
                                os.fsync(sink.fileno())
                                accepted[key] = data
                            if first:
                                raise KeyboardInterrupt("after acceptance")

                        with self.assertRaises(KeyboardInterrupt):
                            run_episodes([vector, graph], lambda request: deepcopy(decision), writer)
                        sink.seek(0)
                        events = [json.loads(line) for line in sink]
                    self.assertEqual(len(attempts), 2)
                    self.assertEqual(attempts[0], attempts[1])
                    terminal = [e for e in events if e["episode"] == vector.id
                                and e["kind"] == "action"]
                    self.assertEqual(len(terminal), 1)
                    self.assertEqual(terminal[0], vector.trace[1])
                    self.assertEqual(terminal[0]["action"], decision)
                    self.assertEqual(vector.status, status)
                    expected = (None if status == "interrupted" else
                                {"text": decision["text"], "citations": decision.get("citations", [])})
                    self.assertEqual(vector.answer, expected)
                    self.assertEqual(graph.status, "interrupted")
                    self.assertEqual(graph.decisions, 0)
                    self.assertIsNone(graph.answer)
                    self.assertEqual(sum(e["episode"] == graph.id and e.get("status") == "interrupted"
                                         for e in events), 1)
                    self.assertEqual(sum(e["episode"] == vector.id and e.get("status") == "interrupted"
                                         for e in events), int(status == "interrupted"))
                    self.assertEqual(vector._published, len(vector.trace))
                    self.assertEqual(len(vector.operational_errors), int(status == "interrupted"))

    def test_terminal_interrupt_with_irrecoverable_sink_preserves_local_error(self):
        for decision, status in ((action("answer", text="verbatim", citations=[]), "answered"),
                                 (action("insufficient", text="no evidence"), "insufficient")):
            for failure in (OSError, KeyboardInterrupt):
                with self.subTest(status=status, failure=failure):
                    vector, graph = pair()
                    attempts, events = [], []

                    def writer(event):
                        if event["episode"] == vector.id and event["kind"] == "action":
                            attempts.append(deepcopy(event))
                            if len(attempts) == 1:
                                raise KeyboardInterrupt("original interruption")
                            raise failure("cannot persist")
                        events.append(event)

                    with self.assertRaisesRegex(KeyboardInterrupt, "original interruption"):
                        run_episodes([vector, graph], lambda request: deepcopy(decision), writer)
                    self.assertEqual(len(attempts), 2)
                    self.assertEqual(attempts[0], attempts[1])
                    self.assertEqual(vector.status, status)
                    self.assertEqual(vector.answer["text"], decision["text"])
                    self.assertEqual(vector._published, 1)
                    self.assertEqual(vector.operational_errors[-1]["status"], "writer_error")
                    self.assertEqual(vector.operational_errors[-1]["exception_type"], failure.__name__)
                    self.assertEqual(vector.trace[-1]["kind"], "failure")
                    self.assertEqual(graph.status, "interrupted")
                    self.assertTrue(any(e["episode"] == graph.id and e.get("status") == "interrupted"
                                        for e in events))

    def test_later_interrupt_does_not_retry_ordinary_writer_error(self):
        for terminal in (False, True):
            with self.subTest(terminal=terminal):
                vector, graph = pair()
                attempts = []

                def writer(event):
                    if event["episode"] == vector.id and (terminal or event["kind"] == "seed"):
                        if terminal and event["kind"] != "action":
                            return
                        attempts.append(deepcopy(event))
                        raise OSError("known broken")

                def decide(request):
                    if request["episode"] == vector.id:
                        return action("answer", text="verbatim", citations=[])
                    raise KeyboardInterrupt("later interruption")

                with self.assertRaisesRegex(KeyboardInterrupt, "later interruption"):
                    run_episodes([vector, graph], decide, writer)
                self.assertEqual(len(attempts), 1)
                self.assertEqual(vector.status, "answered" if terminal else "writer_error")
                self.assertEqual(vector.operational_errors[-1]["exception_type"], "OSError")
                self.assertEqual(graph.status, "interrupted")

    def test_decider_and_writer_get_copies(self):
        vector, _ = pair()

        def decide(request):
            request["seen_passages"].clear()
            return action("insufficient", text="done")

        def writer(event):
            event.clear()

        run_episodes([vector], decide, writer)
        self.assertEqual(len(vector.seen_passages), 4)
        self.assertEqual(vector.trace[0]["kind"], "seed")


if __name__ == "__main__":
    unittest.main()
