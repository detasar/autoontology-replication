"""Private preparation boundary. Never execute historical actions."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from .artifacts import digest, encoded, read_json, read_lines, unique, write_new

REVISIONS = {'beam': '3205395e897e7318c7b094ef4e6047b9b82dbb03', 'ama': 'a5777378066f53229a94557a7b192435cd027909'}
ELIGIBLE = (141,145,146,148,151,152,157,158,159,160,161,162,163,164,165,167,168,169,170,171,172,173,175,176)
ABILITIES = ('abstention','contradiction_resolution','event_ordering','information_extraction','instruction_following','knowledge_update','multi_session_reasoning','preference_following','summarization','temporal_reasoning')
PATTERNS = {
    'credential': re.compile(r'\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{12,}|AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b'),
    'home': re.compile(r'(?:/Users/|/home/)[^/\s"\']+|[A-Za-z]:\\Users\\[^\\\s]+'),
    'ip': re.compile(r'(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])|\b(?:[a-fA-F0-9]{1,4}:){2,}[a-fA-F0-9:]+\b'),
    'email': re.compile(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b'),
}
PRIVATE_BLOCK = re.compile(r'-{5}BEGIN (?P<label>(?:[A-Z0-9]+ )*PRIVATE KEY)-{5}'
                           r'[\s\S]*?-{5}END (?P=label)-{5}')
BEARER = re.compile(r'(?i:\bbearer)[ \t]+[A-Za-z0-9._~+/-]{8,}={0,2}(?=$|[\s\"\',;)}\]])')
UNRESOLVED = re.compile(r'-{5}(?:BEGIN|END) [^\r\n]*PRIVATE KEY|(?i:\bbearer)\s+(?!\[MASKED)')
MARKER = re.compile(r'\s*->->\s*\d+\s*,\s*\d+\s*')
ASSIGNMENT = re.compile(r'''(?i)(?<![\w])(?P<opening>["']?)\b(?P<key>(?:[a-z0-9]+[_-])*(?:api[_-]?key|access[_-]?token|password|secret|authorization))\b(?P<closing>["']?)[ \t\r\n]*[:=][ \t\r\n]*''')
MASKED = re.compile(r'\[MASKED_[A-Z_]+\]')


class SensitiveAmbiguity(ValueError):
    """Sensitive material without a reliably bounded removable value.

    Messages are fixed diagnostics and must never include source fragments.
    """


QUARANTINED = '[QUARANTINED_SENSITIVE_FIELD]'


def reject_authorization(value):
    """Reject the whole field, including keys embedded in another value."""
    if any(match['key'].lower().endswith('authorization') for match in ASSIGNMENT.finditer(value)):
        raise SensitiveAmbiguity('authorization assignment requires field quarantine')


def assignment_spans(value):
    """Parse whole bounded values; reject ambiguous quoting without echoing it."""
    reject_authorization(value)
    cursor = 0
    while match := ASSIGNMENT.search(value, cursor):
        if match['opening'] != match['closing']:
            raise SensitiveAmbiguity('malformed sensitive assignment')
        start = end = match.end()
        if start == len(value):
            raise SensitiveAmbiguity('malformed sensitive assignment')
        quote = value[start] if value[start] in '\"\'' else None
        if quote:
            end += 1
            while end < len(value) and end - start <= 1_000_000:
                if value[end] == '\\':
                    end += 2
                elif value[end] == quote:
                    end += 1
                    break
                else:
                    end += 1
            else:
                raise SensitiveAmbiguity('malformed sensitive assignment')
            if end > len(value) or end < len(value) and value[end] not in ' \t\r\n,;)}]':
                raise SensitiveAmbiguity('ambiguous sensitive assignment')
            payload = value[start+1:end-1]
        else:
            while end < len(value) and value[end] not in ' \t\r\n,;)}]':
                end += 1
            # Include the closing bracket of a previously masked token.
            masked = MASKED.match(value, start)
            if masked:
                end = masked.end()
                if end < len(value) and value[end] not in ' \t\r\n,;)}]':
                    raise SensitiveAmbiguity('ambiguous sensitive assignment')
            payload = value[start:end]
            remainder = value[end:]
            whitespace = remainder[:len(remainder) - len(remainder.lstrip())]
            if not masked and remainder.strip() and any(c in whitespace for c in '\r\n'):
                raise SensitiveAmbiguity('ambiguous sensitive assignment')
            if not masked and value[end:].strip(' \t\r\n') and value[end:].lstrip(' \t\r\n')[0] not in ',;)}]':
                raise SensitiveAmbiguity('ambiguous sensitive assignment')
            if not payload or any(c in payload for c in '\"\'\\'):
                raise SensitiveAmbiguity('malformed sensitive assignment')
        yield match.start(), end, bool(MASKED.fullmatch(payload))
        cursor = end


def text(value):
    if not isinstance(value, str):
        raise ValueError('expected text')
    return value


def sanitize(value, counts):
    value = text(value)
    # Scan the original field before any masking can conceal a matched key.
    reject_authorization(value)
    for name, pattern in (('private_key', PRIVATE_BLOCK), ('bearer', BEARER)):
        value, n = pattern.subn('[MASKED_' + name.upper() + ']', value)
        counts[name] += n
    if UNRESOLVED.search(value):
        raise SensitiveAmbiguity('unresolved sensitive material')
    spans = list(assignment_spans(value))
    for start, end, masked in reversed(spans):
        if not masked:
            value = value[:start] + '[MASKED_ASSIGNMENT]' + value[end:]
            counts['assignment'] += 1
    for name, pattern in PATTERNS.items():
        value, n = pattern.subn('[MASKED_' + name.upper() + ']', value)
        counts[name] += n
    assert_safe(value)
    return value


def assert_safe(value):
    """Re-scan every outbound artifact, including questions and gold."""
    if isinstance(value, dict):
        for v in value.values():
            assert_safe(v)
    elif isinstance(value, list):
        for v in value:
            assert_safe(v)
    elif isinstance(value, str):
        try:
            unsafe_assignment = any(not masked for _, _, masked in assignment_spans(value))
        except ValueError:
            raise ValueError('outbound sensitivity scan failed') from None
        if unsafe_assignment or UNRESOLVED.search(value) or any(p.search(value) for p in PATTERNS.values()):
            raise ValueError('outbound sensitivity scan failed')


def literal(raw):
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > 1_000_000:
        raise ValueError('invalid/oversize probing literal')
    try:
        result = ast.literal_eval(raw)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise ValueError('malformed probing literal') from exc
    if not isinstance(result, dict) or set(result) != set(ABILITIES):
        raise ValueError('ability assignment mismatch')
    return result


def neutral_questions(scope, pairs, counts):
    queries, gold = [], []
    for i, (question, reference, category, rubric) in enumerate(pairs):
        if not text(question).strip():
            raise ValueError('empty question')
        key = f'{scope}:q{i:02d}'
        queries.append({'id': key, 'scope': scope, 'question': sanitize(question, counts)})
        gold.append({'id': key, 'scope': scope, 'category': category, 'reference': sanitize(reference, counts),
                     'rubric': [sanitize(x, counts) for x in rubric]})
    return queries, gold


def beam_projection(rows):
    transcripts, queries, gold, counts = [], [], [], Counter()
    if len(rows) != 20:
        raise ValueError('BEAM requires all 20 histories')
    ids = [int(r['conversation_id']) for r in rows]
    if len(set(ids)) != 20:
        raise ValueError('duplicate conversation')
    for row in sorted(rows, key=lambda r: int(r['conversation_id'])):
        scope = f'beam-{int(row["conversation_id"]):04d}'
        turns = []
        sessions = row['chat']
        if not isinstance(sessions, list) or not sessions:
            raise ValueError('missing sessions')
        for si, session in enumerate(sessions):
            if not isinstance(session, list):
                raise ValueError('unexpected session schema')
            anchor = None
            for mi, message in enumerate(session):
                if (not isinstance(message, dict) or
                        not {'role', 'content'} <= set(message) or
                        set(message) - {'role', 'content', 'time_anchor', 'id', 'index', 'question_type'}):
                    raise ValueError('unexpected BEAM message schema')
                if ('id' in message and type(message['id']) is not int or
                        any(key in message and message[key] is not None and not isinstance(message[key], str)
                            for key in ('index', 'question_type'))):
                    raise ValueError('unexpected BEAM message metadata type')
                role = message['role']
                if role not in {'user','assistant','human','ai','bot','model','agent','customer','system'}:
                    raise ValueError('unexpected BEAM role')
                original = text(message['content'])
                field_counts = Counter()
                try:
                    content = sanitize(MARKER.sub(' ', original), field_counts)
                except SensitiveAmbiguity:
                    content = QUARANTINED
                    counts['quarantined_fields'] += 1
                    counts['quarantined_original_chars'] += len(original)
                else:
                    counts.update(field_counts)
                if message.get('time_anchor'):
                    anchor = sanitize(text(message['time_anchor']), counts)
                    if len(anchor.encode()) > 128:
                        raise ValueError('oversize anchor')
                if content.strip():
                    turns.append({'source_turn': len(turns), 'session': si, 'source_message': mi,
                                  'role': 'user' if role in {'user','human','customer'} else 'assistant' if role != 'system' else 'system',
                                  'content': content, 'time_anchor': anchor})
        if not turns:
            raise ValueError('empty transcript')
        transcripts.append({'id': scope, 'turns': turns})
        probing = literal(row['probing_questions'])
        pairs = []
        for ability in ABILITIES:
            if not isinstance(probing[ability], list) or len(probing[ability]) != 2:
                raise ValueError('expected two questions per ability')
            for q in probing[ability]:
                rubric = q['rubric']
                if not isinstance(rubric, list) or not rubric or any(not isinstance(x, str) or not x.strip() for x in rubric):
                    raise ValueError('invalid atomic rubric')
                reference = q.get('ideal_response', '')
                if not isinstance(reference, str) or ability == 'abstention' and not reference.strip():
                    raise ValueError('invalid BEAM reference')
                pairs.append((q['question'], reference, ability, rubric))
        qs, gs = neutral_questions(scope, pairs, counts)
        queries.extend(qs); gold.extend(gs)
    return transcripts, queries, gold, dict(counts)


def ama_projection(rows, eligibility, source_hash):
    if len(rows) != 36 or sum(len(r['qa_pairs']) for r in rows) != 432:
        raise ValueError('AMA requires 36 histories and 432 QA')
    by_id = {int(r['episode_id']): r for r in rows}
    if len(by_id) != 36 or any(r['domain'] != 'SOFTWARE' or r['task_type'] != 'swebench' for r in rows):
        raise ValueError('AMA source mismatch')
    question_ids = [text(q['question_uuid']) for r in rows for q in r['qa_pairs']]
    if len(set(question_ids)) != 432 or any(not q for q in question_ids):
        raise ValueError('duplicate/missing AMA question UUID')
    if (eligibility.get('source_sha256') != source_hash or eligibility.get('revision') != REVISIONS['ama'] or
            eligibility.get('eligible_ids') != list(ELIGIBLE)):
        raise ValueError('eligibility lineage mismatch')
    excluded = eligibility.get('excluded', [])
    if {r['episode_id'] for r in excluded} != set(by_id) - set(ELIGIBLE) or len(excluded) != 12:
        raise ValueError('exclusion assignment mismatch')
    allowed = {'sensitive','security_sensitive','personal','insufficient_text','out_of_scope'}
    if any(r.get('category') not in allowed for r in excluded):
        raise ValueError('unrecognized exclusion category')
    transcripts, queries, gold, counts = [], [], [], Counter()
    for eid in ELIGIBLE:
        row = by_id[eid]
        scope = f'ama-{eid:04d}'
        turns = [{'source_turn': 0, 'session': 0, 'source_message': 0, 'role': 'user',
                  'time_anchor': None, 'content': 'RECORDED TASK (inert evidence):\n' + sanitize(row['task'], counts)}]
        trajectory = row['trajectory']
        if not isinstance(trajectory, list) or not trajectory or row['num_turns'] != len(trajectory):
            raise ValueError('invalid trajectory extent')
        positions = [t['turn_idx'] for t in trajectory]
        if any(type(x) is not int for x in positions) or positions != sorted(set(positions)):
            raise ValueError('nonchronological trajectory')
        for turn in trajectory:
            for field in ('action', 'observation'):
                value = turn[field]
                if not isinstance(value, str):
                    # Structured tool records stay inert JSON; never import or execute.
                    value = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
                value = sanitize(value, counts)
                if value.strip():
                    turns.append({'source_turn': len(turns), 'session': 0, 'source_message': turn['turn_idx'],
                                  'role': field, 'time_anchor': None, 'content': f'RECORDED {field.upper()} (inert evidence):\n{value}'})
        transcripts.append({'id': scope, 'turns': turns})
        if len(row['qa_pairs']) != 12:
            raise ValueError('AMA requires every question')
        pairs = [(q['question'], q['answer'], text(q['type']), []) for q in row['qa_pairs']]
        qs, gs = neutral_questions(scope, pairs, counts)
        queries.extend(qs); gold.extend(gs)
    return transcripts, queries, gold, dict(counts)


def read_ama_source(source):
    """Read the hashed original JSONL; project SOFTWARE before cohort checks.

    Bound total bytes, individual records and row count before decoding. Never
    expose malformed source text through exception messages.
    """
    limit = 32 * 1024 * 1024
    total, rows, records = 0, [], 0
    with Path(source).open('rb') as stream:
        while True:
            line = stream.readline(limit + 1)
            if not line:
                break
            total += len(line)
            records += 1
            if len(line) > limit or total > 512 * 1024 * 1024 or records > 10000:
                raise ValueError('AMA source exceeds bounds')
            try:
                row = json.loads(line)
            except (ValueError, UnicodeError):
                raise ValueError('malformed AMA JSONL') from None
            if not isinstance(row, dict) or 'domain' not in row:
                raise ValueError('unexpected AMA record')
            if row['domain'] == 'SOFTWARE':
                if set(row) != {'episode_id','task','task_type','domain','success',
                                'num_turns','total_tokens','trajectory','qa_pairs'}:
                    raise ValueError('unexpected AMA source grammar')
                rows.append(row)
                if len(rows) > 36:
                    raise ValueError('too many SOFTWARE histories')
    return rows


def prepare(dataset, source, output, revision, source_sha256, eligibility=None):
    if revision != REVISIONS[dataset] or digest(source) != source_sha256:
        raise ValueError('source revision/digest mismatch')
    if dataset == 'beam':
        import pyarrow.parquet as pq
        rows = pq.read_table(source).to_pylist()
        transcripts, queries, gold, counts = beam_projection(rows)
    else:
        if not eligibility:
            raise ValueError('AMA requires private eligibility manifest')
        transcripts, queries, gold, counts = ama_projection(read_ama_source(source), read_json(eligibility), source_sha256)
    for rows_out in (transcripts, queries, gold):
        unique(rows_out)
        assert_safe(rows_out)
    out = Path(output)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    hashes = {}
    for name, data in (('transcripts', transcripts), ('queries', queries), ('gold', gold)):
        p = out / (name + '.jsonl')
        p.write_bytes(b''.join(encoded(r) for r in data)); p.chmod(0o400)
        hashes[name] = digest(p)
    meta = {'version': 1, 'dataset': dataset, 'revision': revision, 'source_sha256': source_sha256,
            'eligibility_sha256': digest(eligibility) if eligibility else None, 'hashes': hashes,
            'scopes': [r['id'] for r in transcripts], 'ids': [r['id'] for r in queries], 'mask_counts': counts}
    write_new(out / 'cohort.json', meta)
    return {'status': 'prepared', 'histories': len(transcripts), 'assigned': len(queries), 'mask_counts': counts}


def load_projection(root, kind):
    """Build never opens queries/gold; answer never opens transcripts/gold."""
    root = Path(root)
    meta = read_json(root / 'cohort.json')
    path = root / (kind + '.jsonl')
    if digest(path) != meta['hashes'][kind] or meta['revision'] != REVISIONS[meta['dataset']]:
        raise ValueError('artifact lineage mismatch')
    rows = read_lines(path)
    unique(rows)
    if [r['id'] for r in rows] != meta['scopes' if kind == 'transcripts' else 'ids']:
        raise ValueError('assignment mismatch')
    allowed = {'transcripts': {'id','turns'}, 'queries': {'id','scope','question'},
               'gold': {'id','scope','category','reference','rubric'}}[kind]
    if any(set(r) != allowed for r in rows):
        raise ValueError('projection whitelist mismatch')
    if kind == 'transcripts':
        for row in rows:
            turns = row['turns']
            if not isinstance(turns, list) or not turns:
                raise ValueError('missing transcript turns')
            for index, turn in enumerate(turns):
                if (set(turn) != {'source_turn','session','source_message','role','content','time_anchor'} or
                        turn['source_turn'] != index or type(turn['session']) is not int or turn['session'] < 0 or
                        type(turn['source_message']) is not int or turn['source_message'] < 0 or
                        turn['role'] not in {'user','assistant','system','action','observation'} or
                        not isinstance(turn['content'],str) or not turn['content'].strip() or
                        turn['time_anchor'] is not None and (not isinstance(turn['time_anchor'],str) or len(turn['time_anchor'].encode()) > 128)):
                    raise ValueError('transcript turn whitelist/order mismatch')
    else:
        if any(r['scope'] not in meta['scopes'] or not r['id'].startswith(r['scope']+':q') for r in rows):
            raise ValueError('question scope mismatch')
        if kind == 'queries' and any(not isinstance(r['question'],str) or not r['question'].strip() for r in rows):
            raise ValueError('empty question')
    assert_safe(rows)
    return meta, rows


def packets(turns, limit=1400):
    """Conservative UTF-8 byte bound leaves >=600 bytes for native template/prefix.

    Byte-level BPE needs at most one token per byte. Validate full native template
    again before ingestion. Reassembly preserves every original character.
    """
    if not 4 <= limit <= 1400:
        raise ValueError('invalid packet limit')
    result = []
    for original in turns:
        if set(original) != {'source_turn','session','source_message','role','content','time_anchor'}:
            raise ValueError('turn whitelist mismatch')
        content = text(original['content'])
        chunk, size, pieces = [], 0, []
        for char in content:
            n = len(char.encode('utf-8'))
            if size + n > limit:
                pieces.append(''.join(chunk)); chunk, size = [], 0
            chunk.append(char); size += n
        if chunk:
            pieces.append(''.join(chunk))
        for part, piece in enumerate(pieces):
            result.append({**original, 'content': piece, 'part': part, 'index': len(result)})
    if not result:
        raise ValueError('empty history')
    return result
