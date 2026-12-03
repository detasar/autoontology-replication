"""Private Terra subscription entry: python -m aobench.agentic_beam_codex qualify/run.

No CLI discovery, fallback, resume or retry. --cli must name the authorized bundled
executable. Provider checkpoint weights are unknown; the executable hash is NOT a
weights digest. Raw events, input and CLI attestation stay in private evidence.
The JSONL envelope follows the official Codex exec ThreadEvent/ThreadItem schema;
only the exact disabled-host startup notice, completed reasoning text and one
final agent_message are admitted as items.
"""
import argparse
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile
import time
import uuid

from . import agentic_beam as beam
from .artifacts import encoded

MODEL = 'gpt-6.1-terra'
VERSION = '0.171.0-alpha.13.2'
CLI_SHA256 = 'e1c3d034b7fd295d160d6ab412357f9c54241c8ed7a2a861f4730b8a4dd88ddb'
ROUTE = 'codex-chatgpt-terra-low-v1'
AMENDMENT_SHA256 = '000d424be56b6a3718e0c700305e905ded888443efa8ef8121fbcf771ef8be79'
BINDING = {'model': MODEL, 'model_digest': None, 'decision_route': ROUTE,
           'route_amendment_sha256': AMENDMENT_SHA256, 'output_tokens': None}
PROFILE = {'model': MODEL, 'digest': None, 'endpoint': 'codex-exec-chatgpt-subscription',
           'family': 'gpt-6.1-terra', 'reasoning_effort': 'low', 'route': ROUTE,
           'cli_version': VERSION, 'cli_sha256': CLI_SHA256,
           'model_identity_source': 'explicit CLI selection with forced OpenAI ChatGPT login',
           'provider_checkpoint': 'unknown'}
require = beam.require
STARTUP_NOTICE = ('Code Mode is unavailable because code-mode host is disabled. '
                  'Code mode will fail closed; enable `features.code_mode_host` '
                  'and install `codex-code-mode-host`.')
# Feature names verified with this bundled CLI's local `features list`.
DISABLED = ('shell_tool', 'unified_exec', 'unified_exec_tty', 'shell_snapshot',
            'apps', 'plugins', 'remote_plugin', 'recommended_plugins', 'hooks',
            'browser_use', 'browser_use_external', 'computer_use', 'image_generation',
            'view_image', 'multi_agent', 'multi_agent_v2', 'memories', 'skill_search',
            'code_mode', 'code_mode_host', 'goals', 'sleep_tool', 'tool_suggest',
            'daemon_auto_start', 'api_key_model_discovery', 'unbounded_connection_retries')
CONFIG = ('model_reasoning_effort="low"', 'model_provider="openai"',
          'forced_login_method="chatgpt"', 'web_search="disabled"',
          'approval_policy="never"', 'project_doc_max_bytes=0', 'agents.enabled=false', 'mcp_servers={}',
          'plugins={}', 'notify=[]', 'history.persistence="none"',
          'features.skip_host_skill_discovery=true', 'suppress_unstable_features_warning=true')


def environment():
    # Allowlist, rather than a growing blacklist of keys/base URLs/provider knobs.
    allowed = {'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'LC_ALL', 'LC_CTYPE',
               'PATH', 'TMPDIR', '__CF_USER_TEXT_ENCODING'}
    return {k: v for k, v in os.environ.items() if k in allowed}


def arguments(cli, cwd):
    args = [str(cli), 'exec', '--cd', str(cwd), '--ignore-user-config', '--ignore-rules',
            '--ephemeral', '--sandbox', 'read-only', '--skip-git-repo-check', '--json',
            '-m', MODEL]
    for feature in DISABLED:
        args += ['--disable', feature]
    for option in CONFIG:
        args += ['-c', option]
    return args + ['-']


def fingerprint(cli):
    require(Path(cli).is_absolute(), 'absolute executable required')
    raw = beam.read_regular(cli)
    info = Path(cli).stat()
    require(info.st_uid == os.getuid() or info.st_uid == 0, 'unowned executable')
    require(not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH) and os.access(cli, os.X_OK),
            'unsafe executable')
    require(beam.sha(raw) == CLI_SHA256, 'unauthorized executable digest')
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode, beam.sha(raw)]


def payload(messages):
    require(len(messages) == 2 and list(messages[0]) == ['system', beam.PROMPT]
            and messages[1][0] == 'human', 'invalid controller input')
    return (beam.PROMPT + '\n\n' + messages[1][1]).encode()


def validate_partial_event(raw, allowed, ids, *, startup_notice=False):
    """Admit only an unfinished JSON prefix of a whitelisted event schema.

    Completed lines always use strict_json. Even the discarded tail must be
    extendable to an allowed event, so truncation cannot hide a tool envelope.
    """
    import codecs
    import json
    decoder = codecs.getincrementaldecoder('utf-8')()
    text = decoder.decode(raw, final=False)
    pending = decoder.getstate()[0]
    if pending:
        # Some decoders buffer surrogate prefixes (ED A0..BF) even though
        # no continuation can complete them. Check the constrained second
        # byte before treating the tail as a potentially valid character.
        if len(pending) >= 2:
            low, high = {0xe0: (0xa0, 0xbf), 0xed: (0x80, 0x9f),
                         0xf0: (0x90, 0xbf), 0xf4: (0x80, 0x8f)}.get(
                             pending[0], (0x80, 0xbf))
            require(low <= pending[1] <= high, 'impossible partial UTF-8 character')
        # Every completion of a buffered UTF-8 code point is non-ASCII.
        # Make it visible to the existing grammar: only an open free-text
        # string admits it, never punctuation, escapes or fixed identifiers.
        text += '\u0080'
    usage = {k: int for k in ('input_tokens', 'cached_input_tokens', 'output_tokens',
                              'cache_write_input_tokens', 'reasoning_output_tokens')}
    schemas = [{'type': 'thread.started', 'thread_id': ('uuid',)}, {'type': 'turn.started'},
               {'type': 'error', 'message': str},
               {'type': 'turn.failed', 'error': {'message': str}},
               {'type': 'turn.completed', 'usage': usage}]
    if startup_notice:
        schemas += [{'type': 'item.completed', 'item': {
            'id': ('item_id',), 'type': 'error', 'message': STARTUP_NOTICE}}]
    else:
        schemas += [{'type': 'item.completed', 'item': {'id': ('item_id',), 'type': kind, 'text': str}}
                    for kind in ('reasoning', 'agent_message')]

    schemas = [s for s in schemas if s['type'] in allowed]

    class Incomplete(Exception):
        pass

    def matches(schema):
        pos = 0

        def space():
            nonlocal pos
            while pos < len(text) and text[pos] in ' \t\r\n':
                pos += 1

        def token(expected):
            nonlocal pos
            space()
            remaining = text[pos:]
            if len(remaining) < len(expected) and expected.startswith(remaining):
                raise Incomplete()
            require(text.startswith(expected, pos), 'invalid partial event')
            pos += len(expected)

        def identifier(value, tag, partial=False):
            if tag == 'uuid':
                template = 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx'
                return (len(value) <= len(template) and (partial or len(value) == len(template))
                        and all(c in '0123456789abcdef' if t == 'x' else c == t
                                for c, t in zip(value, template)))
            return (('item_'.startswith(value) if partial else False) or
                    (value.startswith('item_') and
                     (bool(value[5:]) or partial) and all(c in '0123456789' for c in value[5:])))

        def string(allowed=None, tag=None):
            nonlocal pos
            space()
            start = pos
            token('"')
            while pos < len(text):
                char = text[pos]
                require(ord(char) >= 32, 'invalid partial string')
                pos += 1
                if char == '"':
                    result = json.loads(text[start:pos])
                    require(allowed is None or result in allowed, 'invalid partial value')
                    require(tag is None or (identifier(result, tag) and
                            (tag != 'item_id' or result not in ids)), 'invalid partial identifier')
                    return result
                if char == '\\':
                    if pos == len(text):
                        break
                    escape = text[pos]
                    require(escape in '"\\/bfnrtu', 'invalid partial escape')
                    pos += 1
                    if escape == 'u':
                        digits = text[pos:pos + 4]
                        require(all(c in '0123456789abcdefABCDEF' for c in digits),
                                'invalid partial unicode')
                        pos += len(digits)
                        if len(digits) < 4:
                            break
            if tag is not None:
                require(identifier(text[start + 1:], tag, partial=True),
                        'invalid partial identifier')
            if allowed is not None:
                # A finite string must still be a prefix of one permitted value.
                fragment = text[start:]
                require(any(json.dumps(v).startswith(fragment) for v in allowed),
                        'invalid partial constant')
            raise Incomplete()

        def value(spec):
            nonlocal pos
            space()
            if isinstance(spec, dict):
                token('{')
                remaining = dict(spec)
                space()
                if pos == len(text):
                    raise Incomplete()
                if text[pos] == '}':
                    require(not remaining, 'missing partial fields')
                    pos += 1
                    return
                while True:
                    key = string(set(remaining))
                    token(':')
                    value(remaining.pop(key))
                    space()
                    if pos == len(text):
                        raise Incomplete()
                    if text[pos] == '}':
                        require(not (set(remaining) - {'cache_write_input_tokens',
                                                       'reasoning_output_tokens'}),
                                'missing partial fields')
                        pos += 1
                        return
                    require(bool(remaining), 'extra partial fields')
                    token(',')
            elif spec is int:
                space()
                if pos == len(text):
                    raise Incomplete()
                match = re.match(r'0|[1-9][0-9]*', text[pos:])
                require(match is not None, 'invalid partial number')
                pos += len(match[0])
                if pos == len(text):
                    raise Incomplete()
            elif isinstance(spec, tuple):
                string(tag=spec[0])
            else:
                string(None if spec is str else {spec})

        try:
            value(schema)
        except Incomplete:
            return True
        return False

    require(bool(text.strip()) and any(matches_safely(s, matches) for s in schemas),
            'invalid interrupted event prefix')


def matches_safely(schema, match):
    try:
        return match(schema)
    except (ValueError, KeyError):
        return False


def parse_stream(raw, *, complete=True):
    """Strict ordered JSONL envelope, with no tool lifecycle or prior conversation."""
    require(isinstance(raw, bytes), 'raw stream required')
    lines = raw.splitlines(keepends=True)
    tail = None
    if not complete and lines and not lines[-1].endswith(b'\n'):
        try:
            beam.strict_json(lines[-1])
        except (ValueError, UnicodeError):
            tail = lines.pop()
    rows = [beam.strict_json(line) for line in lines]
    phase, thread, text, usage, ids = 0, None, None, None, set()
    notice_seen = False
    for row in rows:
        require(isinstance(row, dict), 'invalid event')
        kind = row.get('type')
        if phase in (0, 1, 2, 4) and kind == 'error':
            require(set(row) == {'type', 'message'} and isinstance(row['message'], str),
                    'invalid error event')
            phase = 4
        elif phase in (1, 2, 4) and kind == 'turn.failed':
            require(set(row) == {'type', 'error'} and isinstance(row['error'], dict)
                    and set(row['error']) == {'message'}
                    and isinstance(row['error']['message'], str), 'invalid turn failure')
            phase = 5
        elif phase == 0:
            require(set(row) == {'type', 'thread_id'} and kind == 'thread.started', 'thread required')
            thread = row['thread_id']
            require(isinstance(thread, str) and str(uuid.UUID(thread)) == thread, 'invalid thread')
            phase = 1
        elif phase == 1:
            if kind == 'item.completed':
                require(not notice_seen and set(row) == {'type', 'item'},
                        'invalid startup notice envelope')
                item = row['item']
                require(isinstance(item, dict) and set(item) == {'id', 'type', 'message'}
                        and isinstance(item['id'], str) and re.fullmatch(r'item_\d+', item['id'])
                        and item['id'] not in ids and item['type'] == 'error'
                        and item['message'] == STARTUP_NOTICE, 'invalid startup notice')
                ids.add(item['id'])
                notice_seen = True
            else:
                require(row == {'type': 'turn.started'}, 'one user turn required')
                phase = 2
        elif phase == 2 and kind == 'item.completed':
            require(set(row) == {'type', 'item'}, 'invalid item envelope')
            item = row['item']
            require(isinstance(item, dict) and set(item) == {'id', 'type', 'text'}
                    and isinstance(item['id'], str) and re.fullmatch(r'item_\d+', item['id'])
                    and item['id'] not in ids and isinstance(item['text'], str), 'invalid item')
            ids.add(item['id'])
            require(item['type'] in ('agent_message', 'reasoning') and text is None,
                    'tool or extra message')
            if item['type'] == 'agent_message':
                text = item['text']
        elif phase == 2 and kind == 'turn.completed':
            require(set(row) == {'type', 'usage'} and text is not None, 'missing final message')
            usage = row['usage']
            require(isinstance(usage, dict) and
                    {'input_tokens', 'cached_input_tokens', 'output_tokens'} <= set(usage) <=
                    {'input_tokens', 'cached_input_tokens', 'output_tokens',
                     'cache_write_input_tokens', 'reasoning_output_tokens'} and
                    all(type(v) is int and v >= 0 for v in usage.values()), 'invalid usage')
            require(usage['cached_input_tokens'] <= usage['input_tokens'], 'invalid cached usage')
            phase = 3
        else:
            raise ValueError('unexpected Codex event')
    if tail is not None:
        allowed = {0: {'thread.started', 'error'}, 1: {'turn.started', 'error', 'turn.failed'},
                   2: {'item.completed', 'turn.completed', 'error', 'turn.failed'},
                   4: {'error', 'turn.failed'}}
        admitted = allowed.get(phase, set())
        if phase == 1 and not notice_seen:
            admitted = admitted | {'item.completed'}
        if phase == 2:
            admitted = admitted - ({'item.completed'} if text is not None else {'turn.completed'})
        validate_partial_event(tail, admitted, ids, startup_notice=phase == 1)
    require(not complete or phase == 3, 'incomplete Codex turn')
    return {'thread': thread, 'text': text if phase == 3 else None,
            'usage': usage if phase == 3 else None,
            'completed': phase == 3, 'failed': phase in (4, 5)}


def validate_status(name, stdout, stderr):
    # Admit only known public status bytes, before persisting either stream.
    warning = ('WARNING: proceeding, even though we could not create PATH aliases: '
               'Operation not permitted (os error 1)')
    expected = 'codex-cli ' + VERSION if name == 'version' else 'Logged in using ChatGPT'
    lines = (stdout + stderr).splitlines()
    require(lines.count(expected) == 1 and all(line in (expected, warning) for line in lines),
            'unexpected CLI status')


def verify_preflight(value):
    require(isinstance(value, dict) and set(value) == {'path', 'phase', 'attestation'}
            and value['phase'] == 'validated' and isinstance(value['path'], str)
            and Path(value['path']).is_absolute(), 'missing validated CLI preflight')
    verify_attestation(value['attestation'])


def verify_attestation(value):
    require(isinstance(value, dict) and set(value) == {'identity', 'version', 'login'},
            'missing raw CLI attestation')
    identity = value['identity']
    require(isinstance(identity, list) and len(identity) == 6 and identity[-1] == CLI_SHA256
            and all(type(v) is int and v >= 0 for v in identity[:5]),
            'invalid frozen identity')
    for name in ('version', 'login'):
        item = value[name]
        require(isinstance(item, dict) and set(item) == {'exit', 'stdout_hex', 'stderr_hex'}
                and type(item['exit']) is int and item['exit'] == 0, 'CLI preflight failed')
        stdout, stderr = (bytes.fromhex(item[k]).decode() for k in ('stdout_hex', 'stderr_hex'))
        validate_status(name, stdout, stderr)


class Client:
    def __init__(self, cli, audit):
        self.cli, self.audit, self.env = Path(cli), audit, environment()
        self.identity = fingerprint(self.cli)
        self.threads = set()
        records = {}
        for name, command in (('version', ['--version']), ('login', ['login', 'status'])):
            # Attempts precede even help/login dispatch; these contain no input data.
            audit.set_meta('cli_preflight_attempt', {'command': name, 'path': str(self.cli),
                                                     'identity': self.identity, 'phase': 'started'})
            result = subprocess.run([str(self.cli), *command], env=self.env,
                                    capture_output=True, check=False, timeout=30)
            try:
                require(result.returncode == 0, 'CLI status unsuccessful')
                validate_status(name, result.stdout.decode(), result.stderr.decode())
            except (ValueError, UnicodeError):
                audit.set_meta('cli_preflight_status', {'command': name, 'status': 'rejected',
                                                       'reason': 'unexpected_cli_status'})
                raise ValueError('CLI preflight rejected') from None
            records[name] = {'exit': result.returncode, 'stdout_hex': result.stdout.hex(),
                             'stderr_hex': result.stderr.hex()}
            audit.set_meta('cli_preflight_receipts', records)
        self.attestation = {'identity': self.identity, **records}
        verify_attestation(self.attestation)
        self.check_identity()
        audit.set_meta('cli_preflight', {'path': str(self.cli), 'phase': 'validated',
                                         'attestation': self.attestation})

    def check_identity(self):
        require(fingerprint(self.cli) == self.identity, 'client identity changed')

    def __call__(self, messages):
        raw_input = payload(messages)
        started, cid = time.monotonic(), uuid.uuid4().hex
        fields = {**PROFILE, 'attestation': self.attestation,
                  'input_sha256': beam.sha(raw_input)}
        self.check_identity()
        with tempfile.TemporaryDirectory(prefix='beam-codex-') as temporary:
            cwd = Path(temporary).resolve()
            os.chmod(cwd, 0o700)
            require(cwd.stat().st_uid == os.getuid() and not list(cwd.iterdir()), 'unsafe cwd')
            argv = arguments(self.cli, cwd)
            launch = {'argv': argv, 'cwd_empty': True, 'cwd_owner': os.getuid()}
            self.audit.receipts.emit('decision', started, status='started', call_id=cid,
                                     **fields, launch=launch)
            # Raw bytes go directly to durable private receipt, including timeout/interrupt.
            with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
                code, failure = None, None
                try:
                    result = subprocess.run(argv, cwd=cwd, env=self.env, input=raw_input,
                                            stdout=out, stderr=err, check=False, timeout=300)
                    code = result.returncode
                except (Exception, KeyboardInterrupt) as exc:
                    failure = exc
                out.seek(0)
                err.seek(0)
                raw, stderr = out.read(), err.read()
            receipt = {'raw_hex': raw.hex(), 'raw_sha256': beam.sha(raw),
                       'stderr_hex': stderr.hex(), 'stderr_sha256': beam.sha(stderr),
                       'client_exit': code}
            try:
                if failure is not None:
                    raise failure
                self.check_identity()
                require(code == 0, 'Codex process failed')
                parsed = parse_stream(raw)
                require(parsed['thread'] not in self.threads, 'returned thread reused')
                self.threads.add(parsed['thread'])
            except (Exception, KeyboardInterrupt) as exc:
                self.audit.receipts.emit('decision', started, status='failed', call_id=cid,
                                         **fields, **receipt, exception_type=type(exc).__name__)
                raise
            self.audit.receipts.emit('decision', started, call_id=cid, **fields, **receipt,
                                     request_status='succeeded', finish_reason='stop',
                                     client_thread=parsed['thread'], usage=parsed['usage'])
            return {'text': parsed['text'], 'finish_reason': 'stop', 'usage': parsed['usage']}


def adapters(cli, audit):
    client = Client(cli, audit)
    beam.local.isolate_environment()
    embedding = beam.local.verify_profile(beam.local.LocalProfile(
        beam.EMBED_MODEL, 'sha256:' + beam.EMBED_DIGEST))
    beam.persist(audit, {'episode': '@runtime', 'index': 0, 'kind': 'verified_profiles',
                        'decision': {**PROFILE, 'attestation': client.attestation},
                        'embedding': embedding.metadata()})
    embed, close = beam.guarded_embedding(audit, embedding)
    return embed, client, close


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    run, qualify = sub.add_parser('run'), sub.add_parser('qualify')
    for command in (run, qualify):
        command.add_argument('--cli', required=True, help='absolute authorized bundled executable')
        command.add_argument('--output', required=True)
    for name in ('selection', 'selection-sha', 'snapshot', 'snapshot-sha'):
        run.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    previous = None
    try:
        require(Path(args.cli).is_absolute(), 'absolute executable required')
        require(not os.path.lexists(args.output), 'fresh output required')
        inputs = (beam.synthetic() if args.command == 'qualify' else beam.load_inputs(
            args.selection, args.selection_sha, args.snapshot, args.snapshot_sha))
        def terminate(signum, frame):
            raise KeyboardInterrupt()
        previous = signal.signal(signal.SIGTERM, terminate)
        report = beam.execute(*inputs, args.output, lambda audit: adapters(args.cli, audit),
                              decision_binding=BINDING)
        print(__import__('json').dumps(report, sort_keys=True))
        return 0
    except (Exception, KeyboardInterrupt, beam.GlobalAuditFailure) as exc:
        print(__import__('json').dumps({'status': 'interrupted' if isinstance(exc, KeyboardInterrupt)
                                     else 'failed', 'error': type(exc).__name__}))
        return 130 if isinstance(exc, KeyboardInterrupt) else 1
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)


if __name__ == '__main__':
    raise SystemExit(main())
