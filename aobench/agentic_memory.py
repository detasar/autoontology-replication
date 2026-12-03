"""Deterministic private episode tools; standard library only, no model or grading.

Direct API::

    history = History(data)  # dimension=768; smaller dimensions for fixtures
    vector, graph = paired_episodes(history, question, embed, pair_id="q1")
    run_episodes([vector, graph], decide, write_event)

``embed(text)`` is supplied by a separately verified local adapter. ``decide``
receives a fresh data-only request and returns exactly one action dictionary.
``write_event(event)`` receives every full event, including initial seed candidates;
callers provide durability and deduplicate by the stable ``(episode, index)`` key.
Ordinary writer exceptions are recorded, never retried. An unacknowledged write
interrupted by KeyboardInterrupt is replayed once during interruption cleanup,
with identical event data (and hence identical canonical JSON bytes). No limits on
rounds, actions, hops or duration are imposed. Do not feed private traces to a
public log. This controller neither loads nor consults ground truth.

History schema: {id, passages: [...], nodes: [...], links: [...]}.
Every row requires ``history`` equal to the enclosing history ID and a unique
nonempty string ``id`` within its collection. Passages require string ``text``,
``role``, ``timestamp`` and a nonzero finite numeric ``vector``. Nodes require
string ``label``, ``type``, ``text``, a vector and ``citations`` (local passage ID
strings). Links require local node IDs ``from``, ``to``, string ``relation`` and
``citations``. Empty citation lists are allowed. Extra fields are rejected;
exporters must project native artifacts explicitly. All inputs are copied.

Every action has ``history`` and ``op`` and exactly the following extra fields:

* open: passage_id, page (one previously seen passage; consecutive text pages)
* answer: text, citations (list of passage IDs; unseen/unknown IDs are diagnosed,
  but a structurally valid explicit answer always stops, verbatim)
* insufficient: text
* vector arm only: search(query, page), expand(passage_id, page)
* graph arm only: node_search(query, page), nodes_for_passage(passage_id, page),
  links(node_id, direction, relation, page)

Retrieval pages are zero-based integers, size four. Source opens use 1000-character
consecutive pages with exact Python string offsets and continuation; a passage is
fully opened only after all its pages appear in decision requests. Seeds expose
metadata only, with their full four candidates pinned in every request. Use direction in/out/both and relation
string or None (all relations); no inferred action arguments or query rewriting.
Anchors for expand/nodes_for_passage/links must have been seen. Search results
contain passage metadata only; node text is native graph evidence, never an
implicit source-body read. Link and endpoint citations have separate fields.
Invalid operations (unknown, foreign history, foreign arm, unknown/unseen IDs)
are visible responses and allow another decision. Malformed decision structures
end as ``malformed_decision`` without an answer. Other local failures identify
stage and exception type; no operational failure becomes an abstention.

Requests pin question, arm, schema and seen IDs outside a common recent event
window. ``context`` is the last <=12000 characters of canonical JSON event lines,
updated only at whole-event boundaries. Oversized unpaged events fail explicitly. Full events
remain in ``trace`` and go to the writer. Seen-ID catalogs allow reopening even
when the original discovery has left the window. Callers must not add different
context truncation policies to the two arms. Episodes are scheduled in supplied
order, one decision per active episode per round. Repeated actions are legal.
"""
from copy import deepcopy
import json
import math

PAGE_SIZE = 4
TEXT_PAGE_CHARS = 1000
CONTEXT_CHARS = 12000
_COMMON = {"open": ("passage_id", "page"), "answer": ("text", "citations"),
           "insufficient": ("text",)}
_VECTOR = {"search": ("query", "page"), "expand": ("passage_id", "page")}
_GRAPH = {"node_search": ("query", "page"),
          "nodes_for_passage": ("passage_id", "page"),
          "links": ("node_id", "direction", "relation", "page")}


class ContextError(ValueError):
    """An event cannot be delivered whole under the common context contract."""


class MalformedDecision(ValueError):
    """The decision cannot be interpreted as one structured action."""


def _string(value):
    return isinstance(value, str) and bool(value)


def _unit(vector, dimension):
    if (not isinstance(vector, (list, tuple)) or len(vector) != dimension or
            any(type(x) not in (int, float) for x in vector)):
        raise ValueError("malformed vector")
    try:
        values = [float(x) for x in vector]
        if not all(math.isfinite(x) for x in values):
            raise ValueError("nonfinite vector")
        scale = max(abs(x) for x in values)
        if not scale:
            raise ValueError("zero vector")
        scaled = [x / scale for x in values]
        norm = math.sqrt(math.fsum(x * x for x in scaled))
        return tuple(x / norm for x in scaled)
    except OverflowError as exc:
        raise ValueError("nonfinite vector") from exc


class History:
    """Validated isolated snapshot. The supplied data is never mutated."""

    def __init__(self, data, *, dimension=768):
        if type(dimension) is not int or dimension <= 0:
            raise ValueError("invalid dimension")
        if (not isinstance(data, dict) or set(data) != {"id", "passages", "nodes", "links"}
                or not _string(data["id"])):
            raise ValueError("invalid history")
        self.id = data["id"]
        self.dimension = dimension
        self._vectors = {}
        fields = {
            "passages": {"id", "history", "text", "role", "timestamp", "vector"},
            "nodes": {"id", "history", "label", "type", "text", "vector", "citations"},
            "links": {"id", "history", "from", "to", "relation", "citations"},
        }
        for kind, required in fields.items():
            if not isinstance(data[kind], list):
                raise ValueError("expected row list")
            rows = {}
            for original in data[kind]:
                row = deepcopy(original)
                if (not isinstance(row, dict) or set(row) != required or
                        not _string(row["id"]) or row["id"] in rows or
                        row["history"] != self.id):
                    raise ValueError("malformed, duplicate or foreign row")
                for key in required - {"vector", "citations"}:
                    if not isinstance(row[key], str):
                        raise ValueError("expected string field")
                if "vector" in row:
                    self._vectors[kind, row["id"]] = _unit(row["vector"], dimension)
                if "citations" in row:
                    refs = row["citations"]
                    if (not isinstance(refs, list) or any(not _string(x) for x in refs)
                            or len(set(refs)) != len(refs)):
                        raise ValueError("invalid citations")
                rows[row["id"]] = row
            setattr(self, "_" + kind, rows)
        if len(self._passages) < PAGE_SIZE:
            raise ValueError("four seed passages required")
        for row in [*self._nodes.values(), *self._links.values()]:
            if any(ref not in self._passages for ref in row["citations"]):
                raise ValueError("dangling or foreign citation")
        for row in self._links.values():
            if row["from"] not in self._nodes or row["to"] not in self._nodes:
                raise ValueError("dangling or foreign endpoint")

    def _rank(self, kind, vector):
        query = _unit(vector, self.dimension)
        rows = getattr(self, "_" + kind)
        scores = [(key, math.fsum(a * b for a, b in
                   zip(query, self._vectors[kind, key]))) for key in rows]
        return sorted(scores, key=lambda item: (-item[1], item[0]))

    def _passage(self, key):
        row = self._passages[key]
        return {k: deepcopy(row[k]) for k in ("id", "history", "role", "timestamp", "text")}

    def _node(self, key):
        return {k: deepcopy(v) for k, v in self._nodes[key].items() if k != "vector"}


def paired_episodes(history, question, embed, *, pair_id):
    """Embed once and rank once, exposing identical four candidates in both arms."""
    if not isinstance(question, str) or not _string(pair_id) or not callable(embed):
        raise ValueError("invalid pair configuration")
    seeds = [key for key, _ in history._rank("passages", embed(question))[:PAGE_SIZE]]
    return tuple(Episode(history, question, embed, arm=arm,
                         episode_id=pair_id + ":" + arm, seeds=seeds)
                 for arm in ("vector", "graph"))


class Episode:
    """Mutable controller state; use paired_episodes for matched initialization."""

    def __init__(self, history, question, embed, *, arm, episode_id, seeds):
        if arm not in ("vector", "graph"):
            raise ValueError("invalid arm")
        if (len(seeds) != PAGE_SIZE or len(set(seeds)) != PAGE_SIZE or
                any(key not in history._passages for key in seeds)):
            raise ValueError("invalid common seeds")
        self.history, self.question, self.embed = history, question, embed
        self.arm, self.id = arm, episode_id
        self.seen_passages = set(seeds)
        self.opened_passages = set()
        self.opened_pages = {}
        self.seed_candidates = [{k: v for k, v in history._passage(key).items()
                                 if k != "text"} for key in seeds]
        self.seen_nodes, self.seen_links = set(), set()
        self.status, self.answer = "active", None
        self.operational_errors = []
        self.trace, self.context = [], ""
        self._published = 0
        self.decisions = 0
        try:
            self._record("seed", passages=self.seed_candidates)
        except ContextError as exc:
            self.status = "context_error"
            diagnostic = {"status": self.status, "exception_type": type(exc).__name__,
                          "message": str(exc)}
            self.operational_errors.append(diagnostic)
            self._record("failure", **diagnostic)

    def _record(self, kind, **payload):
        event = {"episode": self.id, "history": self.history.id, "arm": self.arm,
                 "index": len(self.trace), "kind": kind, **deepcopy(payload)}
        line = json.dumps(event, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
        if len(line) > CONTEXT_CHARS:
            raise ContextError("event exceeds context capacity without a fitting page")
        self.trace.append(event)
        lines = [part + "\n" for part in self.context.split("\n") if part] + [line]
        while sum(map(len, lines)) > CONTEXT_CHARS:
            lines.pop(0)
        self.context = "".join(lines)

    def request(self):
        """Fresh model input; neither snapshot nor full trace is exposed."""
        schema = {**_COMMON, **(_VECTOR if self.arm == "vector" else _GRAPH)}
        # Credit only complete source pages actually included in this decision input.
        for line in self.context.split("\n"):
            if not line:
                continue
            event = json.loads(line)
            if event["kind"] != "action" or event["action"]["op"] != "open":
                continue
            response = event["response"]
            if "passage" not in response:
                continue
            key = response["passage"]["id"]
            pages = self.opened_pages.setdefault(key, set())
            pages.add(response["page"])
            total = max(1, math.ceil(response["total_chars"] / TEXT_PAGE_CHARS))
            if len(pages) == total:
                self.opened_passages.add(key)
        return {"episode": self.id, "history": self.history.id, "arm": self.arm,
                "question": self.question, "context": self.context,
                "actions": {op: ["history", "op", *fields] for op, fields in schema.items()},
                "seed_candidates": deepcopy(self.seed_candidates),
                "source_page_contract": {"chars": TEXT_PAGE_CHARS, "origin": 0,
                                         "coordinates": "Python string indices [start, end)"},
                "opened_pages": {key: sorted(pages) for key, pages in self.opened_pages.items()},
                "seen_passages": sorted(self.seen_passages),
                "opened_passages": sorted(self.opened_passages),
                "seen_nodes": sorted(self.seen_nodes), "seen_links": sorted(self.seen_links)}

    def _validate_action(self, action):
        if (not isinstance(action, dict) or not _string(action.get("op")) or
                not _string(action.get("history"))):
            raise MalformedDecision("expected action object with history and op")
        # Ensure even unknown actions are plain JSON data, never executable objects.
        try:
            json.dumps(action, allow_nan=False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise MalformedDecision("action is not finite JSON data") from exc
        op = action["op"]
        schemas = {**_COMMON, **_VECTOR, **_GRAPH}
        if op not in schemas:
            return "unknown operation"
        if set(action) != {"op", "history", *schemas[op]}:
            raise MalformedDecision("wrong action fields")
        for key in schemas[op]:
            value = action[key]
            if key == "page":
                valid = type(value) is int and value >= 0
            elif key == "citations":
                valid = isinstance(value, list) and all(_string(x) for x in value)
            elif key == "relation":
                valid = value is None or isinstance(value, str)
            elif key == "direction":
                valid = value in ("in", "out", "both")
            else:
                valid = isinstance(value, str)
            if not valid:
                raise MalformedDecision("invalid action field: " + key)
        if action["history"] != self.history.id:
            return "foreign history"
        if op in (_GRAPH if self.arm == "vector" else _VECTOR):
            return "operation unavailable in this arm"
        if op in ("open", "expand", "nodes_for_passage"):
            if action["passage_id"] not in self.seen_passages:
                return "unknown or unseen passage"
        if op == "links" and action["node_id"] not in self.seen_nodes:
            return "unknown or unseen node"
        return None

    def _page(self, rows, page):
        start = page * PAGE_SIZE
        return {"items": rows[start:start + PAGE_SIZE], "page": page,
                "next_page": page + 1 if start + PAGE_SIZE < len(rows) else None}

    def _remember_nodes(self, nodes):
        for node in nodes:
            self.seen_nodes.add(node["id"])
            self.seen_passages.update(node["citations"])

    def step(self, action):
        """Apply one data action, append its response; no decision or writer call."""
        if self.status != "active":
            raise ValueError("episode already ended")
        previous = (self.seen_passages.copy(), self.seen_nodes.copy(), self.seen_links.copy(),
                    self.status, self.answer)
        error = self._validate_action(action)
        if error:
            response = {"status": "invalid_operation", "reason": error}
        else:
            response = self._execute(action)
        try:
            self._record("action", action=action, response=response)
        except ContextError:
            (self.seen_passages, self.seen_nodes, self.seen_links,
             self.status, self.answer) = previous
            raise
        return deepcopy(response)

    def _execute(self, action):
        h, op = self.history, action["op"]
        if op == "open":
            key = action["passage_id"]
            passage = h._passage(key)
            text, page = passage["text"], action["page"]
            total = max(1, math.ceil(len(text) / TEXT_PAGE_CHARS))
            if page >= total:
                return {"status": "invalid_operation", "reason": "source page out of range"}
            start = page * TEXT_PAGE_CHARS
            end = min(start + TEXT_PAGE_CHARS, len(text))
            passage["text"] = text[start:end]
            return {"passage": passage, "page": page, "start": start, "end": end,
                    "total_chars": len(text), "next_page": page + 1 if page + 1 < total else None}
        if op == "answer":
            self.status = "answered"
            self.answer = {"text": action["text"], "citations": list(action["citations"])}
            return {"status": self.status,
                    "unopened_citations": [x for x in action["citations"] if x not in self.opened_passages],
                    "unknown_citations": [x for x in action["citations"] if x not in h._passages]}
        if op == "insufficient":
            self.status = "insufficient"
            self.answer = {"text": action["text"], "citations": []}
            return {"status": self.status}
        if op in ("search", "expand", "node_search"):
            kind = "nodes" if op == "node_search" else "passages"
            vector = (h._passages[action["passage_id"]]["vector"] if op == "expand"
                      else self.embed(action["query"]))
            ranked = h._rank(kind, vector)
            rows = []
            for key, score in ranked:
                item = h._node(key) if kind == "nodes" else {
                    k: h._passages[key][k] for k in ("id", "history", "role", "timestamp")}
                rows.append({**item, "score": score})
            response = self._page(rows, action["page"])
            if kind == "nodes":
                self._remember_nodes(response["items"])
            else:
                self.seen_passages.update(row["id"] for row in response["items"])
            return response
        if op == "nodes_for_passage":
            rows = [h._node(key) for key in sorted(h._nodes)
                    if action["passage_id"] in h._nodes[key]["citations"]]
            response = self._page(rows, action["page"])
            self._remember_nodes(response["items"])
            return response
        rows = []
        for key, link in sorted(h._links.items()):
            anchor, direction = action["node_id"], action["direction"]
            adjacent = ((direction in ("out", "both") and link["from"] == anchor) or
                        (direction in ("in", "both") and link["to"] == anchor))
            if not adjacent or (action["relation"] is not None and link["relation"] != action["relation"]):
                continue
            rows.append({"id": key, "from": link["from"], "to": link["to"],
                         "relation": link["relation"], "link_citations": list(link["citations"]),
                         "endpoints": {side: h._node(link[side]) for side in ("from", "to")}})
        response = self._page(rows, action["page"])
        for item in response["items"]:
            self.seen_links.add(item["id"])
            self.seen_passages.update(item["link_citations"])
            self._remember_nodes(item["endpoints"].values())
        return response


def run_episodes(episodes, decide, write_event):
    """Run to natural stops/errors in deterministic round-robin order.

    Decision/transport exceptions, malformed decisions, tool exceptions and writer
    exceptions before submission have distinct statuses and no answer. A writer
    failure after explicit submission preserves that stop and its answer, with a
    separate operational_errors entry. Writer failure is retained locally and
    not retried through the same failing sink for that episode. KeyboardInterrupt
    is recorded for all active episodes; pending events, including submitted
    terminal actions, are reconciled before re-raising for operator control.
    Writers must deduplicate uncertain writes by (episode, index), since an
    interrupt can arrive after persistence but before acknowledgment. Cleanup
    attempts publication once; further failures remain explicit local errors.
    """
    episodes = list(episodes)
    if len({ep.id for ep in episodes}) != len(episodes):
        raise ValueError("duplicate episode ID")

    broken_writers = set()

    def publish(ep):
        while ep._published < len(ep.trace):
            try:
                write_event(deepcopy(ep.trace[ep._published]))
            except Exception:
                broken_writers.add(ep.id)
                raise
            ep._published += 1

    def fail(ep, status, exc, action=None):
        if ep.status == "active":
            ep.status, ep.answer = status, None
        diagnostic = {"status": status, "exception_type": type(exc).__name__,
                      "message": str(exc)}
        ep.operational_errors.append(diagnostic)
        try:
            ep._record("failure", **diagnostic, attempted_action=action)
        except ContextError:
            ep._record("failure", status=status, exception_type=type(exc).__name__,
                       message="diagnostic exceeds context capacity; retained in operational_errors")

    try:
        for ep in episodes:
            try:
                publish(ep)
            except Exception as exc:
                fail(ep, "writer_error", exc)
        while any(ep.status == "active" for ep in episodes):
            for ep in episodes:
                if ep.status != "active":
                    continue
                ep.decisions += 1
                try:
                    action = decide(ep.request())
                except Exception as exc:
                    fail(ep, "decision_error", exc)
                else:
                    try:
                        ep.step(action)
                    except ContextError as exc:
                        fail(ep, "context_error", exc)
                    except MalformedDecision as exc:
                        # Retain serializable malformed data without coercing objects.
                        try:
                            attempted = json.loads(json.dumps(action, allow_nan=False))
                        except (TypeError, ValueError, OverflowError):
                            attempted = None
                        fail(ep, "malformed_decision", exc, attempted)
                    except Exception as exc:
                        fail(ep, "tool_error", exc, action)
                try:
                    publish(ep)
                except Exception as exc:
                    fail(ep, "writer_error", exc)
    except KeyboardInterrupt as exc:
        for ep in episodes:
            if ep.status == "active":
                fail(ep, "interrupted", exc)
            if ep.id not in broken_writers and ep._published < len(ep.trace):
                try:
                    publish(ep)
                except (Exception, KeyboardInterrupt) as sink_exc:
                    fail(ep, "writer_error", sink_exc)
        raise
    return episodes
