"""Explicit digest-pinned Ollama transport; no fallback or metered route.

Input profiles contain {model,digest} and optionally reasoning_effort="none"
for verified qwen35 only. Inventory verification precedes
HTTP dispatch but is not atomic with Ollama resolving a deliberately retagged alias.
"""
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
import threading
import uuid

OLLAMA = 'http://127.0.0.1:11434'
ENDPOINT = OLLAMA + '/v1'
DUMMY_KEY = 'local-only-unused'
_environment_lock = threading.Lock()
_verification = ContextVar('local_inventory_verification', default=None)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def isolate_environment():
    """Process-bound local route only; never edits shell/user configuration."""
    with _environment_lock:
        for key in list(os.environ):
            name = key.upper()
            if (name.startswith(('OPENAI_', 'LANGCHAIN_', 'LANGSMITH_')) or
                    name in {'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY',
                             'CUSTOM_HEADERS', 'ADMIN_KEY', 'WEBHOOK_SECRET', 'ORG_ID',
                             'PROJECT', 'PROJECT_ID', 'NETRC', 'SSL_CERT_FILE', 'SSL_CERT_DIR'}):
                del os.environ[key]
        os.environ.update(LANGCHAIN_TRACING_V2='false', LANGSMITH_TRACING='false')


def normalize_digest(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:sha256:)?[0-9a-f]{64}', value):
        raise ValueError('full sha256 model digest required')
    return 'sha256:' + value.removeprefix('sha256:')


@dataclass(frozen=True)
class LocalProfile:
    model: str
    digest: str
    family: str | None = None

    reasoning_effort: str | None = None

    def effective_reasoning_effort(self):
        if self.reasoning_effort is not None:
            if self.reasoning_effort != "none" or self.family != "qwen35":
                raise ValueError("explicit reasoning effort requires verified qwen35 and none")
            return "none"
        return "low" if self.family == "gpt-oss" else None

    def metadata(self):
        fields = {'model': self.model, 'digest': self.digest, 'endpoint': ENDPOINT}
        if self.family is not None:
            fields.update(family=self.family, reasoning_effort='low' if self.family == 'gpt-oss' else None)
        if self.reasoning_effort is not None:
            fields.update(reasoning_effort=self.effective_reasoning_effort(), ollama_think=False)
        return fields


def load_profile(path):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('duplicate profile field')
            obj[key] = value
        return obj
    value = json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique)
    if (not isinstance(value, dict) or not {'model', 'digest'} <= set(value)
            or set(value) - {'model', 'digest', 'reasoning_effort'}):
        raise ValueError('local profile requires model, digest and optional reasoning_effort')
    model = value['model']
    if not isinstance(model, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]*:[A-Za-z0-9][A-Za-z0-9._-]*', model):
        raise ValueError('explicit Ollama model tag required')
    if 'reasoning_effort' in value and value['reasoning_effort'] != 'none':
        raise ValueError('only explicit reasoning_effort none is supported')
    return LocalProfile(model, normalize_digest(value['digest']),
                        reasoning_effort=value.get('reasoning_effort'))


def has_remote_metadata(value):
    if isinstance(value, dict):
        return any((key in {'remote_host', 'remote_model', 'cloud'} and bool(item)) or
                   has_remote_metadata(item) for key, item in value.items())
    if isinstance(value, list):
        return any(has_remote_metadata(item) for item in value)
    return False


def verify_profile(profile):
    """Validate the entire inventory, the exact alias, digest and native family."""
    import httpx
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=10) as client:
            response = client.get(OLLAMA + '/api/tags')
            response.raise_for_status()
            inventory = response.json()
            if not isinstance(inventory, dict) or not isinstance(inventory.get('models'), list):
                raise ValueError()
            models = inventory['models']
            aliases = set()
            match = None
            for row in models:
                if not isinstance(row, dict):
                    raise ValueError()
                name = row.get('name')
                if not isinstance(name, str) or not name or name in aliases or row.get('model', name) != name:
                    raise ValueError()
                aliases.add(name)
                digest = normalize_digest(row.get('digest'))
                if has_remote_metadata(row):
                    raise ValueError()
                if name == profile.model:
                    if digest != normalize_digest(profile.digest):
                        raise ValueError()
                    family = row.get('details', {}).get('family')
                    if family is None or family == '':
                        response = client.post(OLLAMA + '/api/show', json={'model': profile.model})
                        response.raise_for_status()
                        shown = response.json()
                        if not isinstance(shown, dict) or has_remote_metadata(shown):
                            raise ValueError()
                        family = shown.get('details', {}).get('family')
                    if not isinstance(family, str) or not family:
                        raise ValueError()
                    if profile.family is not None and family != profile.family:
                        raise ValueError()
                    match = replace(profile, digest=digest, family=family)
                    match.effective_reasoning_effort()
            if match is None:
                raise ValueError()
            return match
    except Exception:
        raise ValueError('local inventory verification failed') from None


def transport_clients(path, *, profile=None, receipts=None):
    """Allowlist URL and headers, ignore proxy/netrc, verify just before dispatch."""
    import httpx
    def unique_settings(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('duplicate local request field')
            obj[key] = value
        return obj
    def guard(request):
        if request.method != 'POST' or str(request.url) != OLLAMA + path:
            raise ValueError('non-loopback inference request refused')
        if path == '/v1/chat/completions':
            # Apply after SDK request construction so its 120s timeout cannot
            # override the local response-read allowance at the HTTP transport.
            request.extensions['timeout'] = httpx.Timeout(120, read=900).as_dict()
        # Rebuild headers instead of forwarding SDK/env or caller-added secrets.
        raw_response = request.headers.get('X-Stainless-Raw-Response')
        request.headers.clear()
        request.headers.update({'Content-Type': 'application/json', 'Authorization': 'Bearer ' + DUMMY_KEY,
                                'Host': '127.0.0.1:11434', 'Content-Length': str(len(request.content))})
        # The pinned SDK reads this internal flag again when parsing the reply.
        if raw_response in {'true', 'raw'}:
            request.headers['X-Stainless-Raw-Response'] = raw_response
        if profile is not None:
            isolate_environment()
            body = json.loads(request.content, object_pairs_hook=unique_settings)
            # Match ASCII protocol keys only: Python Unicode case folding is
            # not the same operation as Go's JSON field matching.
            ascii_lower = str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')
            guarded = {'model', 'stream', 'temperature', 'reasoning_effort',
                       'think', 'thinking', 'options', 'reasoning'}
            if any(not k.isascii() or (k.translate(ascii_lower) in guarded and k != k.translate(ascii_lower))
                   for k in body):
                raise ValueError('ambiguous local request field casing')
            if body.get('model') != profile.model or body.get('stream'):
                raise ValueError('unregistered local request')
            verified = verify_profile(profile)
            if path == '/v1/chat/completions':
                effort = verified.effective_reasoning_effort()
                if (body.get('temperature') != 0 or body.get('reasoning_effort') != effort
                        or (effort is None and 'reasoning_effort' in body)
                        # Ollama's Go decoder matches fields without regard to
                        # casing; nested reasoning takes precedence over effort.
                        or any(k in ('think', 'thinking', 'options', 'reasoning') for k in body)):
                    raise ValueError('unregistered local completion settings')
            attestation = {'inventory_verified_at': timestamp(), **verified.metadata()}
            if path == '/v1/chat/completions' and verified.reasoning_effort is not None:
                attestation['request_reasoning_effort'] = body['reasoning_effort']
            _verification.set(attestation)
            request.extensions['local_verification'] = attestation
            if receipts is not None:
                started = time.monotonic()
                request.extensions['local_started'] = started
                request.extensions['local_call_id'] = uuid.uuid4().hex
                receipts.emit('embedding', started, status='started', timestamp=timestamp(),
                              call_id=request.extensions['local_call_id'], **attestation)
    async def async_guard(request):
        # Inventory uses its own non-proxied bounded client; context stays in task.
        guard(request)
    def response_guard(response):
        if profile is None or receipts is None:
            return
        started = response.request.extensions['local_started']
        try:
            response.read()
            if response.status_code != 200 or response.json().get('model') != profile.model:
                raise ValueError()
        except Exception:
            receipts.emit('embedding', started, status='failed', timestamp=timestamp(),
                          call_id=response.request.extensions['local_call_id'],
                          **response.request.extensions['local_verification'])
            raise ValueError('local embedding response refused') from None
        receipts.emit('embedding', started, status='ok', timestamp=timestamp(), request_status='succeeded',
                      call_id=response.request.extensions['local_call_id'],
                      **response.request.extensions['local_verification'])
    async def async_response_guard(response):
        await response.aread()
        response_guard(response)
    return (httpx.Client(trust_env=False, follow_redirects=False, timeout=120,
                         event_hooks={'request': [guard], 'response': [response_guard]}),
            httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=120,
                              event_hooks={'request': [async_guard], 'response': [async_response_guard]}))


def selected_profile(args):
    path = getattr(args, 'local_profile', None)
    if path is None:
        return None
    isolate_environment()
    return verify_profile(load_profile(path))


def require_same_profile(build, profile):
    actual = build.get('local_profile')
    if (actual != (profile.metadata() if profile else None) or
            (profile and profile.reasoning_effort is not None and actual.get('ollama_think') is not False)):
        raise ValueError('build/answer local model profile mismatch')


def client_payload(profile, max_tokens):
    if type(max_tokens) is not int or not 0 < max_tokens <= 32768:
        raise ValueError('invalid local role token budget')
    payload = dict(model=profile.model, api_key=DUMMY_KEY, base_url=ENDPOINT,
                   temperature=0, max_tokens=max_tokens, use_responses_api=False,
                   max_retries=0, timeout=120, openai_proxy='',
                   organization=None, default_headers={}, default_query={})
    effort = profile.effective_reasoning_effort()
    if effort is not None:
        payload['reasoning_effort'] = effort
    return payload


def make_chat(profile, receipts, max_tokens, *, kind='model', gate=None):
    import logging
    import threading
    isolate_environment()
    logging.disable(logging.CRITICAL)
    profile = verify_profile(profile)
    from langchain_openai import ChatOpenAI
    gate = gate or threading.BoundedSemaphore(1)

    def emit(started, call_id, status, result=None):
        fields = dict(_verification.get() or profile.metadata())
        if result is not None:
            if profile.reasoning_effort is not None and fields.get('request_reasoning_effort') != 'none':
                raise ValueError('missing local request reasoning proof')
            fields.update(request_status='succeeded', finish_reason=(result.generations[0].generation_info or {}).get('finish_reason'))
        receipts.emit(kind, started, status=status, call_id=call_id, timestamp=timestamp(), **fields)

    def validate(result):
        if not result.generations or (result.llm_output or {}).get('model_name') != profile.model:
            raise ValueError('returned local model differs from pinned alias')
        return result

    class PinnedChat(ChatOpenAI):
        def _create_chat_result(self, response, *args, **kwargs):
            model = response.get('model') if isinstance(response, dict) else getattr(response, 'model', None)
            if model != profile.model:
                raise ValueError('returned local model differs from pinned alias')
            return super()._create_chat_result(response, *args, **kwargs)

        def _generate(self, *args, **kwargs):
            with gate:
                _verification.set(None)
                started, call_id = time.monotonic(), uuid.uuid4().hex
                emit(started, call_id, 'started')
                try:
                    result = validate(super()._generate(*args, **kwargs))
                except Exception:
                    emit(started, call_id, 'failed')
                    raise ValueError('local model request failed') from None
                emit(started, call_id, 'ok', result)
                return result

        async def _agenerate(self, *args, **kwargs):
            import asyncio
            # No worker can acquire after this coroutine has been cancelled.
            # A successful nonblocking acquire enters finally before the next await.
            while not gate.acquire(blocking=False):
                await asyncio.sleep(0.01)
            try:
                _verification.set(None)
                started, call_id = time.monotonic(), uuid.uuid4().hex
                emit(started, call_id, 'started')
                result = validate(await super()._agenerate(*args, **kwargs))
                emit(started, call_id, 'ok', result)
                return result
            except Exception:
                emit(started, call_id, 'failed')
                raise ValueError('local model request failed') from None
            finally:
                gate.release()

    sync, asynchronous = transport_clients('/v1/chat/completions', profile=profile)
    return PinnedChat(**client_payload(profile, max_tokens), http_client=sync,
                      http_async_client=asynchronous)
