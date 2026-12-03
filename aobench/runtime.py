"""Process-local bridge; install BEFORE importing upstream model consumers."""
import asyncio
import hashlib
import importlib
import logging
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid
from . import UPSTREAM_REV
from .artifacts import encoded

EMBED_ENDPOINT = "http://127.0.0.1:11434/v1"
EMBED_MODEL = "embeddinggemma:latest"
REASONING_MODEL = "gpt-6.1-sol"
ROUTINE_MODEL = "gpt-5.4-nano-2026-03-17"
EMBED_DIGEST = "85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1"
_installed = False


def resolve_upstream(upstream=None):
    value = upstream or os.environ.get("AO_UPSTREAM")
    if not value:
        raise ValueError("set AO_UPSTREAM or supply --upstream for native operations")
    return Path(value).expanduser().resolve(strict=True)


def client_payload(model, max_tokens, key):
    if model not in {REASONING_MODEL, ROUTINE_MODEL}:
        raise ValueError("unregistered model")
    return dict(model=model, api_key=key, base_url="https://api.openai.com/v1", max_tokens=max_tokens,
                reasoning_effort="low" if model == REASONING_MODEL else "none",
                use_responses_api=True, store=False, max_retries=0, timeout=120)


def prefix(model, input_type):
    if model != EMBED_MODEL or input_type not in {"query", "passage"}:
        raise ValueError("unregistered embedding configuration")
    return "task: search result | query: " if input_type == "query" else "title: none | text: "


def prose(message):
    text = getattr(message, "text", None)
    if isinstance(text, str):
        return text
    if callable(text):
        return text()
    content = getattr(message, "content", message)
    if not isinstance(content, str):
        raise TypeError("nontext prose response")
    return content


class Receipts:
    """Only explicitly selected scalar metadata leaves this boundary."""
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.counts = {}

    def emit(self, kind, started, *, status="ok", **fields):
        record = {"call_id": uuid.uuid4().hex, "kind": kind, "status": status,
                  "seconds": time.monotonic() - started, **fields}
        with self.lock:
            self.counts[(kind, status)] = self.counts.get((kind, status), 0) + 1
            with self.path.open("ab") as f:
                f.write(encoded(record))
                f.flush()
                os.fsync(f.fileno())


def _key():
    # This function is evaluated only when a coordinator actually builds a client.
    value = os.environ.get("OPENAI_API_KEY")
    if not value and os.environ.get("OPENAI_API_KEY_FILE"):
        value = Path(os.environ["OPENAI_API_KEY_FILE"]).read_text().strip()
    if not value:
        raise ValueError("OPENAI_API_KEY or OPENAI_API_KEY_FILE is required")
    return value


def install(upstream, receipts, *, workers=1, sql_timeout=30.0, max_rows=100000, local_profile=None):
    global _installed
    if _installed or any(k.startswith("auto_ontology") for k in sys.modules):
        raise RuntimeError("runtime requires a fresh process before upstream imports")
    if not 1 <= workers <= 16:
        raise ValueError("workers must be 1..16")
    if local_profile is not None:
        from .local_inference import verify_profile, isolate_environment, LocalProfile
        isolate_environment()
        local_profile = verify_profile(local_profile)
        embedding_profile = verify_profile(LocalProfile(EMBED_MODEL, 'sha256:' + EMBED_DIGEST))
    reasoning_model = local_profile.model if local_profile else REASONING_MODEL
    routine_model = local_profile.model if local_profile else ROUTINE_MODEL
    endpoint = EMBED_ENDPOINT if local_profile else "https://api.openai.com/v1"
    source = resolve_upstream(upstream)
    # Fixed argv, read-only git queries; never execute data-supplied commands.
    head = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True, check=True).stdout
    if head != UPSTREAM_REV or dirty:
        raise RuntimeError("pinned upstream source mismatch or tracked modifications")
    sys.path.insert(0, str(source))
    # Do not place the real OpenAI credential in ANY upstream env triplet.
    for role, model, endpoint in (("REASONING", reasoning_model, endpoint),
                                  ("NON_REASONING", routine_model, endpoint),
                                  ("EMBED", EMBED_MODEL, EMBED_ENDPOINT),
                                  ("RERANK", EMBED_MODEL, EMBED_ENDPOINT)):
        os.environ.update({f"{role}_MODEL": model, f"{role}_ENDPOINT": endpoint, f"{role}_API_KEY": "local-only-unused"})
    os.environ.update(TEXT_TO_SQL_REACT_MAX_TOOL_CALLS="10", TEXT_TO_SQL_REACT_MAX_SQL_RUNS="4",
                      TEXT_TO_SQL_REACT_MODEL_RETRIES="1", LLM_MAX_INFLIGHT=str(workers),
                      SEMANTIC_LLM_MAX_INFLIGHT=str(workers), TEXT_TO_SQL_REACT_MAX_SIBLING_COUNTS="0")
    # Upstream logs include SQL, prompt fragments and transport error bodies.
    # The private journal records safe statuses; no upstream handlers may emit them.
    os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
    logging.disable(logging.CRITICAL)
    llm = importlib.import_module("auto_ontology.utils.llm_invoke")
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import HumanMessage
    gate = threading.BoundedSemaphore(workers)

    def metadata(result):
        message = result.generations[0].message
        meta = message.response_metadata or {}
        usage = message.usage_metadata or {}
        tokens = {k: usage.get(k) for k in ("input_tokens", "output_tokens", "total_tokens")}
        for parent, key in (("input_token_details", "cache_read"), ("output_token_details", "reasoning")):
            tokens[key] = (usage.get(parent) or {}).get(key)
        # No response content or arbitrary metadata is serialized.
        return {"provider_id": meta.get("id"), "model": meta.get("model_name"), "tokens": tokens}

    class MeasuredChat(ChatOpenAI):
        def _generate(self, *args, **kwargs):
            with gate:
                started = time.monotonic()
                cid = uuid.uuid4().hex
                receipts.emit("model", started, status="started", call_id=cid)
                try:
                    result = super()._generate(*args, **kwargs)
                except Exception:
                    receipts.emit("model", started, status="unknown_cost", call_id=cid)
                    raise
                receipts.emit("model", started, call_id=cid, **metadata(result))
                return result

        async def _agenerate(self, *args, **kwargs):
            await asyncio.to_thread(gate.acquire)
            started = time.monotonic()
            cid = uuid.uuid4().hex
            receipts.emit("model", started, status="started", call_id=cid)
            try:
                result = await super()._agenerate(*args, **kwargs)
                receipts.emit("model", started, call_id=cid, **metadata(result))
                return result
            except Exception:
                receipts.emit("model", started, status="unknown_cost", call_id=cid)
                raise
            finally:
                gate.release()

    def build_client(*, model, api_key, base_url, temperature, max_tokens):
        if local_profile is not None:
            from .local_inference import make_chat
            if model != local_profile.model or base_url != EMBED_ENDPOINT:
                raise ValueError("unregistered local model or endpoint")
            return make_chat(local_profile, receipts, max_tokens, gate=gate)
        import httpx
        return MeasuredChat(**client_payload(model, max_tokens, _key()), http_client=httpx.Client(trust_env=False), http_async_client=httpx.AsyncClient(trust_env=False))

    llm._build_client = build_client
    llm._MODEL_NAME = reasoning_model
    llm._NON_REASONING_MODEL_NAME = routine_model
    llm.RETRY_MAX_ATTEMPTS = 1
    llm._reasoning_fallback_client = lambda client: None
    def invoke_once(client, messages, **kwargs):
        with llm._inflight_guard():
            return client.invoke(messages)
    llm.invoke_with_retry = invoke_once
    def text_once(client, prompt):
        return prose(invoke_once(client, [HumanMessage(content=prompt)]))
    llm._invoke_text_once = text_once
    llm._safe_invoke_text = text_once
    # Structured output helpers retain their native LangChain parser/schema validation.
    embed = importlib.import_module("auto_ontology.utils.embedding")
    embed._text_prefix = prefix
    original_embed = embed.embed_texts
    def embed_texts(texts, params, input_type, **kwargs):
        if (params.embed_invoke_url, params.api_key, params.model_name) != (EMBED_ENDPOINT, "local-only-unused", EMBED_MODEL):
            raise ValueError("embedding endpoint/key/model must remain local")
        started = time.monotonic()
        local_metadata = {}
        if local_profile is not None:
            from .local_inference import timestamp
            local_metadata = {**embedding_profile.metadata(), 'timestamp': timestamp()}
        try:
            vectors = original_embed(texts, params, input_type, **kwargs)
            if any(v is not None and len(v) != 768 for v in vectors):
                raise ValueError("embedding dimension mismatch")
            receipts.emit("embedding", started, texts=len(texts), input_type=input_type, **local_metadata)
            return vectors
        except Exception:
            receipts.emit("embedding", started, status="failed", texts=len(texts), input_type=input_type, **local_metadata)
            if local_profile is not None:
                raise ValueError("local embedding request failed") from None
            raise
    embed.embed_texts = embed_texts
    # Bound the nested embedding fanout and remove transport retries.
    old_new_client = embed._new_client
    def local_client(params, http_client=None):
        import httpx
        if (params.embed_invoke_url, params.api_key) != (EMBED_ENDPOINT, "local-only-unused"):
            raise ValueError("embedding client must remain local")
        if local_profile is not None:
            from .local_inference import isolate_environment, transport_clients
            from openai import OpenAI
            isolate_environment()
            if params.model_name != EMBED_MODEL:
                raise ValueError("unregistered embedding model")
            # Never adopt an upstream/caller transport in explicit local mode.
            sync, _ = transport_clients('/v1/embeddings', profile=embedding_profile, receipts=receipts)
            return OpenAI(base_url=EMBED_ENDPOINT, api_key="local-only-unused", max_retries=0,
                          organization=None, project=None, default_headers={}, default_query={},
                          http_client=sync)
        return old_new_client(params, http_client=http_client or httpx.Client(trust_env=False))
    embed._new_client = local_client
    old_params = embed.get_embed_params
    from dataclasses import replace
    embed.get_embed_params = lambda: replace(old_params(), nim_http_max_concurrent=1)
    import auto_ontology.utils as utils
    utils.get_embed_params = embed.get_embed_params
    retriever = importlib.import_module("auto_ontology.utils.retriever")
    retriever.embed_texts = embed_texts
    retriever.get_embed_params = embed.get_embed_params
    retriever._QUERY_ATTEMPTS = 1
    embed._REQUEST_RETRIES = 0
    embed._INTERACTIVE_RETRIES = 0
    old_retry = embed._embed_with_retry
    embed._embed_with_retry = lambda fn, part, **kw: old_retry(fn, part, **{**kw, "attempts": 1})
    from auto_ontology.vdb.postgres import PostgresVDB
    old_init = PostgresVDB.__init__
    def vdb_init(self, **kwargs):
        kwargs["vector_size"] = 768
        old_init(self, **kwargs)
    PostgresVDB.__init__ = vdb_init
    rerank = importlib.import_module("auto_ontology.utils.rerank")
    def scores(query, documents, **kwargs):
        started = time.monotonic()
        try:
            params = embed.get_embed_params()
            q = embed.embed_texts([query], params, "query")[0]
            docs = embed.embed_texts(documents, params, "passage")
            def cosine(d):
                if not q or not d:
                    return -1.0
                den = math.sqrt(sum(x*x for x in q) * sum(x*x for x in d))
                return sum(x*y for x, y in zip(q, d)) / den if den else -1.0
            result = [cosine(d) for d in docs]
            receipts.emit("rerank", started, documents=len(documents))
            return result
        except Exception:
            receipts.emit("rerank", started, status="failed", documents=len(documents))
            raise
    rerank._scores = scores
    from .sqlite import install_connector_guard
    install_connector_guard(sql_timeout, max_rows)
    _installed = True
    return {**({"local_profile": local_profile.metadata(), "local_embedding_profile": embedding_profile.metadata()} if local_profile else {}),
            "upstream_revision": head, "python": sys.version, "embedding_model": EMBED_MODEL,
            "embedding_digest_expected": EMBED_DIGEST, "vector_size": 768, "model": reasoning_model,
            "routine_model": routine_model, "workers": workers, "provider_retries": 0,
            "tool_calls": 10, "sql_runs": 4, "sql_timeout": sql_timeout, "max_rows": max_rows}
