import ast
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from aobench.artifacts import digest, encoded, read_json, write_new
from aobench.memory_data import (ABILITIES, ELIGIBLE, REVISIONS, ama_projection, assert_safe,
                                 beam_projection, SensitiveAmbiguity, QUARANTINED, literal, load_projection, packets, prepare, sanitize)


def beam_rows():
    probing = {a:[{'question':f'Question {i}?','ideal_response':'answer','rubric':['one','two']} for i in range(2)] for a in ABILITIES}
    return [{'conversation_id':i, 'chat':[[{'role':'user','content':'hello ->-> 2,9','time_anchor':'2024-03-15'},
                                          {'role':'assistant','content':'world'}]],
             'probing_questions':repr(probing)} for i in range(20)]


def ama_rows():
    return [{'episode_id':i,'domain':'SOFTWARE','task_type':'swebench','success':True,'num_turns':1,
             'total_tokens':100,'task':'Fix parser in src/parser.py','trajectory':[{'turn_idx':0,'action':{'command':'echo inert'},
             'observation':'source at /home/example/src/parser.py'}],
             'qa_pairs':[{'question':f'What {j}?','answer':'parser','type':'fact','question_uuid':f'{i}-{j}'} for j in range(12)]}
            for i in range(141,177)]


def authorization_fields():
    auth = 'Author' + 'ization'
    opaque = 'synthetic' + 'opaque' * 4
    fields = [auth + ': ' + scheme + ' ' + opaque
              for scheme in ('Bearer', 'Basic', 'Negotiate', 'CustomScheme')]
    fields += [auth + ': "Bearer ' + opaque + '"' + separator + ' response=' + opaque
               for separator in (',', ';')]
    fields += [auth + ': Bearer ' + opaque + '\r\n\t' + opaque,
               auth + ': [MASKED_BEARER]\n ' + opaque,
               auth + ': [MASKED_ASSIGNMENT]',
               auth + ': [MASKED_ASSIGNMENT]suffix',
               '{' + json.dumps(auth) + '\n :\r\n' + json.dumps(opaque) + '}',
               "'service-" + auth.lower() + "'\n= '" + opaque + "'",
               'SERVICE_' + auth.upper() + ': ' + opaque,
               auth + ': "Bearer" ' + opaque,
               auth + ':',
               'pass' + 'word=' + json.dumps(auth + ': ' + opaque),
               'pass' + 'word=[MASKED_ASSIGNMENT], secret=' + json.dumps(auth + ': ' + opaque),
               '🧪 Bearer ' + opaque + '; ' + auth + ': ' + opaque]
    return fields


class MemoryDataTests(unittest.TestCase):
    def test_full_schema_missing_ordinary_references(self):
        rows = beam_rows()
        for row in rows:
            probing = ast.literal_eval(row['probing_questions'])
            for ability, questions in probing.items():
                if ability != 'abstention':
                    for question in questions:
                        del question['ideal_response']
            row['probing_questions'] = repr(probing)
        _, qs, gold, _ = beam_projection(rows)
        self.assertEqual(len(qs), 400)
        self.assertEqual(sum(g['reference'] == '' for g in gold), 360)
        for bad in ('', None, 3):
            probing = ast.literal_eval(rows[0]['probing_questions'])
            probing['abstention'][0]['ideal_response'] = bad
            rows[0]['probing_questions'] = repr(probing)
            with self.assertRaisesRegex(ValueError, 'BEAM reference'):
                beam_projection(rows)

    def test_verified_six_key_metadata_is_validated_but_never_projected(self):
        rows = beam_rows()
        baseline = beam_projection(rows)
        for row in rows:
            for index, message in enumerate(row['chat'][0]):
                message.setdefault('time_anchor', None)
                message.update(id=100 - index, index='unused-position', question_type='unused-label')
        self.assertEqual(beam_projection(rows), baseline)
        rows[0]['chat'][0][0]['index'] = None
        rows[0]['chat'][0][0]['question_type'] = None
        self.assertEqual(beam_projection(rows), baseline)
        for key, bad in (('id', True), ('id', None), ('id', '1'),
                         ('index', 1), ('question_type', []), ('unrelated', 'unused')):
            message = rows[0]['chat'][0][0]
            original = dict(message)
            message[key] = bad
            with self.subTest(key=key, kind=type(bad).__name__), self.assertRaises(ValueError):
                beam_projection(rows)
            message.clear()
            message.update(original)

    def test_multiline_json_assignment_separators(self):
        opaque = 'synthetic' + 'opaque' * 4
        for key in ('pass' + 'word', 'SERVICE_' + 'API_KEY', 'service-' + 'access-token'):
            for before, after in (('\n', ' '), ('\r\n\t', '\n'), (' ', '\r\n')):
                raw = '{' + json.dumps(key) + before + ':' + after + json.dumps(opaque) + '}'
                counts = Counter()
                safe = sanitize(raw, counts)
                self.assertNotIn(opaque, safe)
                self.assertEqual(counts['assignment'], 1)
                assert_safe(safe)
                with self.assertRaisesRegex(ValueError, '^outbound sensitivity scan failed$'):
                    assert_safe(raw)

    def test_authorization_always_rejects_original_field_before_masking(self):
        fields = authorization_fields()
        for index, raw in enumerate(fields):
            counts = Counter()
            with self.subTest(index=index):
                with self.assertRaisesRegex(SensitiveAmbiguity, '^authorization assignment requires field quarantine$'):
                    sanitize(raw, counts)
                self.assertEqual(counts, Counter())
                for outbound in (raw, {'question': [raw]}):
                    with self.assertRaisesRegex(ValueError, '^outbound sensitivity scan failed$'):
                        assert_safe(outbound)
        rows = beam_rows()
        for index, raw in enumerate(fields):
            rows[index]['chat'][0][0]['content'] = raw + ' ->-> 2,9'
        ts, qs, gs, counts = beam_projection(rows)
        self.assertEqual((len(ts), len(qs), len(gs)), (20, 400, 400))
        self.assertEqual({key: n for key, n in counts.items() if n}, {
            'quarantined_fields': len(fields),
            'quarantined_original_chars': sum(len(raw + ' ->-> 2,9') for raw in fields)})
        for index in range(len(fields)):
            self.assertEqual(ts[index]['turns'][0], {
                'source_turn': 0, 'session': 0, 'source_message': 0, 'role': 'user',
                'content': QUARANTINED, 'time_anchor': '2024-03-15'})
            self.assertEqual(ts[index]['turns'][1]['content'], 'world')
        assert_safe([ts, qs, gs])

    def test_assignment_quoted_values_and_fail_closed(self):
        for raw in (r'password="many words with \"escaped\" tail"',
                    r"secret='many words with \'escaped\' tail'",
                    r'{"api_key": "many words \\ and \" tail"}',
                    "{'access_token': 'many words'}", 'password=single'):
            with self.subTest(raw=raw):
                counts = Counter()
                safe = sanitize(raw, counts)
                self.assertEqual(counts['assignment'], 1)
                self.assertNotIn('tail', safe)
                self.assertNotIn('words', safe)
                assert_safe(safe)
                with self.assertRaises(ValueError):
                    assert_safe(raw)
        for raw in ('password="unclosed words', "secret='ends with escape\\",
                    'password="closed"tail', '"password\': "value"', 'password=',
                    'password=[MASKED_ASSIGNMENT]tail'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                sanitize(raw, Counter())
            with self.assertRaises(ValueError):
                assert_safe(raw)
        for raw in ('password=[MASKED_ASSIGNMENT]', '"api_key": "[MASKED_ASSIGNMENT]"'):
            assert_safe(raw)
            assert_safe(sanitize(raw, Counter()))

    def test_generic_namespaces_and_multiline_boundaries(self):
        opaque = 'synthetic' + 'opaque' * 4
        keys = ['DB_' + 'PASSWORD', 'SERVICE_' + 'API_KEY', 'service-' + 'api-key']
        values = []
        for key in keys:
            values += [key + '=' + opaque,
                       json.dumps({key: 'many words\twith "quotes" and \\ tail'})]
        for raw in values:
            with self.subTest(index=values.index(raw)):
                safe = sanitize(raw, Counter())
                self.assertNotIn(opaque, safe)
                self.assertNotIn('tail', safe)
                assert_safe(safe)
                with self.assertRaisesRegex(ValueError, '^outbound sensitivity scan failed$'):
                    assert_safe(raw)
        # Nonassignments remain ordinary text.
        ordinary = 'Discuss ' + keys[0] + ' and ' + keys[1]
        self.assertEqual(sanitize(ordinary, Counter()), ordinary)
        for raw in (keys[0] + '=first\n continuation',
                    keys[0] + '=first\\\n continuation'):
            with self.assertRaises(SensitiveAmbiguity):
                sanitize(raw, Counter())
            with self.assertRaisesRegex(ValueError, '^outbound sensitivity scan failed$'):
                assert_safe(raw)

    def test_beam_only_whole_field_quarantine_and_counts(self):
        key = 'pass' + 'word'
        bad = ['prefix ' + key + '="unterminated synthetic tail',
               'Bearer ' + 'short', '-' * 5 + 'BEGIN PRIVATE KEY' + '-' * 5,
               authorization_fields()[0]]
        rows = beam_rows()
        for index, raw in enumerate(bad):
            rows[index]['chat'][0][0]['content'] = raw + ' ->-> 2,9'
        ts, qs, gs, counts = beam_projection(rows)
        self.assertEqual((len(ts), len(qs), len(gs)), (20, 400, 400))
        self.assertEqual(counts['quarantined_fields'], len(bad))
        self.assertEqual(counts['quarantined_original_chars'],
                         sum(len(raw + ' ->-> 2,9') for raw in bad))
        for index in range(len(bad)):
            turn = ts[index]['turns'][0]
            self.assertEqual(turn, {'source_turn':0, 'session':0, 'source_message':0,
                                   'role':'user', 'content':QUARANTINED, 'time_anchor':'2024-03-15'})
            self.assertEqual(len(ts[index]['turns']), 2)
        assert_safe([ts, qs, gs])
        for raw in bad:
            for field in ('question', 'rubric', 'ideal_response'):
                rows = beam_rows()
                probing = ast.literal_eval(rows[0]['probing_questions'])
                probing[ABILITIES[0]][0][field] = [raw] if field == 'rubric' else raw
                rows[0]['probing_questions'] = repr(probing)
                with self.assertRaises(SensitiveAmbiguity):
                    beam_projection(rows)
            rows = beam_rows()
            rows[0]['chat'][0][0]['time_anchor'] = raw
            with self.assertRaises(SensitiveAmbiguity):
                beam_projection(rows)
        for content in (None, {}, 7):
            rows = beam_rows()
            rows[0]['chat'][0][0]['content'] = content
            with self.assertRaisesRegex(ValueError, '^expected text$'):
                beam_projection(rows)
        rows = beam_rows()
        rows[0]['chat'][0][0]['unexpected'] = bad[0]
        with self.assertRaisesRegex(ValueError, '^unexpected BEAM message schema$'):
            beam_projection(rows)
        manifest = {'revision':REVISIONS['ama'], 'source_sha256':'hash',
                    'eligible_ids':list(ELIGIBLE), 'excluded':[
                        {'episode_id':i, 'category':'sensitive'} for i in range(141,177) if i not in ELIGIBLE]}
        for raw in bad:
            for field in ('task', 'action', 'observation', 'question', 'answer'):
                rows = ama_rows()
                if field == 'task':
                    rows[0][field] = raw
                elif field in ('action', 'observation'):
                    rows[0]['trajectory'][0][field] = raw
                else:
                    rows[0]['qa_pairs'][0][field] = raw
                with self.assertRaises(SensitiveAmbiguity):
                    ama_projection(rows, manifest, 'hash')

    def test_full_beam_and_neutral_projection(self):
        rows = beam_rows()
        ts,qs,gs,counts = beam_projection(rows)
        self.assertEqual((len(ts),len(qs),len(gs)),(20,400,400))
        self.assertEqual(set(qs[0]),{'id','scope','question'})
        self.assertEqual(qs[0]['id'],'beam-0000:q00')
        self.assertFalse(any(a in json.dumps(ts) or a in json.dumps(qs) for a in ABILITIES))
        self.assertNotIn('->->',ts[0]['turns'][0]['content'])
        self.assertEqual(Counter(g['category'] for g in gs),{a:40 for a in ABILITIES})
        rows[1]['conversation_id'] = 0
        with self.assertRaises(ValueError):
            beam_projection(rows)

    def test_malformed_literal_and_cohort(self):
        for raw in ("__import__('os').system('false')",'[]','{}','x'*1_000_001):
            with self.subTest(raw=raw[:20]), self.assertRaises(ValueError):
                literal(raw)
        rows = beam_rows(); rows[0]['chat'] = [{}]
        with self.assertRaises(ValueError):
            beam_projection(rows)

    def test_ama_manifest_and_gold_separation(self):
        rows = ama_rows()
        manifest = {'revision':REVISIONS['ama'],'source_sha256':'hash','eligible_ids':list(ELIGIBLE),
                    'excluded':[{'episode_id':i,'category':'sensitive'} for i in range(141,177) if i not in ELIGIBLE]}
        ts,qs,gs,counts = ama_projection(rows,manifest,'hash')
        self.assertEqual((len(ts),len(qs)),(24,288))
        self.assertEqual([t['id'] for t in ts],[f'ama-{i:04d}' for i in ELIGIBLE])
        self.assertEqual(counts['home'],24)
        raw = json.dumps(ts)
        for key in ('success','qa_pairs','question_uuid','total_tokens','rubric'):
            self.assertNotIn(key,raw)
        self.assertIn('src/parser.py',raw)
        self.assertIn('echo inert',raw)
        manifest['source_sha256'] = 'other'
        with self.assertRaises(ValueError):
            ama_projection(rows,manifest,'hash')

    def test_utf8_complete_packets(self):
        body = ('🧪中文İ\n'*6000) + 'end'
        turn = {'source_turn':5,'session':2,'source_message':9,'role':'observation','content':body,'time_anchor':None}
        parts = packets([turn])
        self.assertEqual(''.join(p['content'] for p in parts),body)
        self.assertTrue(all(len(p['content'].encode()) <= 1400 for p in parts))
        self.assertEqual([p['index'] for p in parts],list(range(len(parts))))
        self.assertTrue(all(p['source_turn']==5 and p['source_message']==9 for p in parts))
        with self.assertRaises(ValueError):
            packets([turn],2048)

    def test_sensitivity_fail_closed(self):
        c = Counter()
        fake = 'sk-' + 'x' * 19
        safe = sanitize('token ' + fake + ' at 192.168.1.1 /Users/sample/project a@example.com',c)
        self.assertEqual(sum(c.values()),4)
        assert_safe(safe)
        with self.assertRaises(ValueError):
            sanitize('-' * 5 + 'BEGIN RSA PRIVATE KEY' + '-' * 5,c)
        with self.assertRaises(ValueError):
            assert_safe({'question':'password=unsafe'})

    def test_complete_secret_redaction_preserves_full_beam(self):
        begin = '-' * 5 + 'BEGIN RSA PRIVATE KEY' + '-' * 5
        end = '-' * 5 + 'END RSA PRIVATE KEY' + '-' * 5
        payload = 'dummy-body-' + 'x' * 48
        bearer = 'Bearer ' + 'y' * 32 + '/+=='
        rows = beam_rows()
        rows[0]['chat'][0][0]['content'] = begin + '\n' + payload + '\n' + end + ' ' + bearer
        ts, qs, gs, counts = beam_projection(rows)
        self.assertEqual((len(ts), len(qs), len(gs)), (20, 400, 400))
        self.assertEqual(counts['private_key'], 1)
        self.assertEqual(counts['bearer'], 1)
        self.assertNotIn(payload, json.dumps(ts))
        self.assertNotIn('y' * 32, json.dumps(ts))
        assert_safe([ts, qs, gs])
        for value in (begin + '\n' + payload, end, begin + '\n' + payload + '\n' + end.replace('RSA', 'EC'),
                      'Bearer short', 'Bearer ' + 'z' * 16 + ':unresolved'):
            with self.subTest(kind=value[:6]), self.assertRaisesRegex(ValueError, 'unresolved sensitive material'):
                sanitize(value, Counter())
            with self.assertRaisesRegex(ValueError, 'outbound sensitivity scan failed'):
                assert_safe(value)

    def test_prepare_original_ama_jsonl_projects_software(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'open_end_qa_set.jsonl'
            # Unrelated domains must be projected out before SOFTWARE validation.
            source.write_bytes(b''.join(encoded(row) for row in
                                        [{'domain':'OTHER', 'task':'unrelated'}] + ama_rows()))
            sha = digest(source)
            eligibility = root / 'eligibility.json'
            write_new(eligibility, {'revision':REVISIONS['ama'], 'source_sha256':sha,
                      'eligible_ids':list(ELIGIBLE), 'excluded':[
                          {'episode_id':i, 'category':'sensitive'} for i in range(141,177) if i not in ELIGIBLE]})
            out = root / 'cohort'
            result = prepare('ama', source, out, REVISIONS['ama'], sha, eligibility)
            self.assertEqual((result['histories'], result['assigned']), (24,288))
            self.assertEqual(read_json(out / 'cohort.json')['source_sha256'], sha)
            _, transcripts = load_projection(out, 'transcripts')
            self.assertEqual(len(transcripts), 24)
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                prepare('ama', source, root / 'wrong', REVISIONS['ama'], 'wrong', eligibility)
            source.write_bytes(b'not json\n')
            with self.assertRaisesRegex(ValueError, 'malformed AMA JSONL'):
                prepare('ama', source, root / 'malformed', REVISIONS['ama'], digest(source), eligibility)
            source.write_bytes(encoded(ama_rows()[0]))
            with self.assertRaisesRegex(ValueError, '36 histories'):
                prepare('ama', source, root / 'short', REVISIONS['ama'], digest(source), eligibility)

    def test_prepare_hashes_and_projection_reads(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); source = root/'source.parquet'; source.write_bytes(b'synthetic')
            out = root/'cohort'
            class Table:
                def to_pylist(self):
                    return beam_rows()
            with patch('pyarrow.parquet.read_table',return_value=Table()):
                result = prepare('beam',source,out,REVISIONS['beam'],digest(source))
            self.assertEqual(result['assigned'],400)
            query_bytes = (out/'queries.jsonl').read_bytes()
            (out/'gold.jsonl').unlink(); (out/'queries.jsonl').unlink()
            meta,ts = load_projection(out,'transcripts')
            self.assertEqual(len(ts),20)
            (out/'transcripts.jsonl').chmod(0o600)
            (out/'transcripts.jsonl').write_bytes(b'{}\n')
            with self.assertRaises(ValueError):
                load_projection(out,'transcripts')
            (out/'queries.jsonl').write_bytes(query_bytes)
            _, queries = load_projection(out,'queries')
            self.assertEqual(len(queries),400)  # Gold absent, transcript corrupt: neither is opened.

    def test_no_dynamic_execution_in_memory_modules(self):
        for path in Path('aobench').glob('memory*.py'):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node,ast.Call):
                    self.assertFalse(isinstance(node.func,ast.Name) and node.func.id in {'eval','exec','compile'})
                    self.assertFalse(any(k.arg=='shell' for k in node.keywords))
