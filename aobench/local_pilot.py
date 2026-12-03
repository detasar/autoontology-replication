"""Private, deterministic stage adapter. Generation/scoring belong to existing CLIs.

No calls occur on import or prepare. Verification reads artifacts without opening
journals, invoking models, or modifying a previously verified run.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import ipaddress
import math
import os
from pathlib import Path
import random
import re
import signal
import stat
import subprocess
import sys
import time

from . import UPSTREAM_REV
from .artifacts import digest, encoded, read_json, read_lines, unique, write_new
from .cli import instrument_hash, validate_coverage
from .local_inference import ENDPOINT, load_profile, normalize_digest
from .memory_data import load_projection
from .memory_judge import AMA_REV
from .runtime import EMBED_DIGEST, EMBED_MODEL

GIT_ENV = {'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_OPTIONAL_LOCKS': '0'}

STAGES = ('prepare', 'spanish', 'turkish', 'memory', 'verify')
REPO = Path(__file__).resolve().parent.parent


def require(condition, message='pilot validation failed'):
    if not condition:
        raise ValueError(message)


def absolute(value, *, exists=True):
    p = Path(value)
    require(p.is_absolute(), 'absolute path required')
    require(not p.is_symlink(), 'symlink input refused')
    return p.resolve(strict=exists)


def git_source(root, revision):
    for args, expected in ((['rev-parse', 'HEAD'], revision),
                           (['status', '--porcelain', '--untracked-files=no'], '')):
        result = subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                                text=True, check=True, env={'PATH': os.environ.get('PATH', '/usr/bin:/bin'), **GIT_ENV})
        require(result.stdout.strip() == expected, 'source revision/cleanliness mismatch')


def validate_plan(plan):
    require(plan['version'] == 1 and plan['upstream_revision'] == UPSTREAM_REV)
    require(plan['judge']['reference_revision'] == AMA_REV)
    require(set(plan['cohorts']) == {'es', 'tr', 'ama'})
    require(normalize_digest(plan['embedding']['digest']) == 'sha256:' + EMBED_DIGEST)
    require(plan['embedding']['model'] == EMBED_MODEL)
    pg = plan['postgres']
    require(pg['host'] in ('127.0.0.1', '::1', 'localhost'))
    require(type(pg['port']) is int and 1 <= pg['port'] <= 65535)
    require(pg['registry_db'] == 'postgres')
    require(re.fullmatch(r'aobench_[a-z0-9_]{1,28}_', pg['prefix']) is not None)
    require(isinstance(pg['user'], str) and bool(pg['user']))
    require(re.fullmatch(r'[^\s]+@sha256:[0-9a-f]{64}', pg['image']) is not None)
    limits = plan['limits']
    require(limits['native_workers'] == 1 and limits['sql_timeout_seconds'] == 30
            and limits['max_rows'] == 100000 and limits['require_receipts_match'] is True
            and limits['incremental_metered_model_api_budget_usd'] == 0)
    for key, spec in plan['cohorts'].items():
        require(re.fullmatch('[0-9a-f]{64}', spec['sha256']) is not None)
        ids = spec['ids']
        require(isinstance(ids, list) and len(ids) == len(set(ids)) and bool(ids))
        require(len(ids) == {'es': 3, 'tr': 2, 'ama': 12}[key])
        require(all(isinstance(i, str) for i in ids))
    require(plan['cohorts']['ama']['scope'].startswith('ama-'))
    for name in profile_names(plan):
        require(isinstance(plan[name]['model'], str))
        normalize_digest(plan[name]['digest'])
    absolute(plan['upstream_checkout'])
    # Virtualenv Python is normally a symlink. Validate its target but preserve
    # the original invocation path so Python still discovers the virtualenv.
    interpreter = Path(plan['upstream_python'])
    require(interpreter.is_absolute() and interpreter.is_file() and os.access(interpreter, os.X_OK))
    absolute(plan['judge']['reference_root'])


def source_slice(spec, key):
    """Validate original bytes before selecting in original order, including gold."""
    root = absolute(spec['root'])
    require(digest(root / 'cohort.json') == spec['sha256'], 'source cohort digest mismatch')
    meta = read_json(root / 'cohort.json')
    ids = spec['ids']
    if key == 'ama':
        require(meta['dataset'] == 'ama')
        selected = {}
        for kind in ('transcripts', 'queries', 'gold'):
            _, rows = load_projection(root, kind)
            selected[kind] = [r for r in rows if (r['id'] == spec['scope'] if kind == 'transcripts'
                                                 else r['id'] in ids)]
            require([r['id'] for r in selected[kind]] == ([spec['scope']] if kind == 'transcripts' else ids))
            if kind != 'transcripts':
                require(all(r['scope'] == spec['scope'] for r in selected[kind]))
        meta = {**meta, 'ids': ids, 'scopes': [spec['scope']]}
    else:
        from .datasets import cohort
        meta, inputs = cohort(root)
        require(meta['dataset'] == {'es': 'multispider', 'tr': 'turspider'}[key])
        require(digest(root / 'gold.jsonl') == meta['gold_sha256'], 'source gold digest mismatch')
        gold = read_lines(root / 'gold.jsonl')
        require(list(unique(gold)) == meta['ids'])
        selected = {kind: [r for r in rows if r['id'] in ids]
                    for kind, rows in (('inputs', inputs), ('gold', gold))}
        for rows in selected.values():
            require([r['id'] for r in rows] == ids)
            require(all(r['db_id'] == spec['database'] for r in rows))
        meta = {**meta, 'ids': ids, 'databases': {spec['database']: meta['databases'][spec['database']]}}
    meta['pilot_source_cohort_sha256'] = spec['sha256']
    return meta, selected


def prepared_inventory(root):
    return {str(p.relative_to(root)): digest(p) for dirname in ('cohorts', 'profiles')
            for p in sorted((root / dirname).rglob('*')) if p.is_file()}


def frozen_profile(spec):
    """Preserve legacy plan coercion, plus the one explicitly registered option."""
    return {k: spec[k] for k in ('model', 'digest', 'reasoning_effort') if k in spec}


def profile_names(plan):
    return ('generation', 'judge') + (('memory_generation',) if 'memory_generation' in plan else ())


def prepared_profiles(plan, output):
    for name in profile_names(plan):
        path = output / 'profiles' / (name + '.json')
        require(read_json(path) == frozen_profile(plan[name]), 'prepared profile differs from plan')
        load_profile(path)  # Grammar only, including during offline verification.


def prepare(plan_path, output):
    plan = read_json(plan_path)
    validate_plan(plan)
    git_source(absolute(plan['upstream_checkout']), UPSTREAM_REV)
    git_source(absolute(plan['judge']['reference_root']), AMA_REV)
    slices = {key: source_slice(spec, key) for key, spec in plan['cohorts'].items()}
    # Fail before creating output on invalid source. Never overwrite existing work.
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(output, 0o700)
    for directory in ('cohorts', 'profiles', 'commands', 'databases'):
        (output / directory).mkdir(mode=0o700)
    for key, (meta, selected) in slices.items():
        dest = output / 'cohorts' / key
        dest.mkdir(mode=0o700)
        hashes = {}
        for kind, rows in selected.items():
            p = dest / (kind + '.jsonl')
            p.write_bytes(b''.join(encoded(row) for row in rows))
            p.chmod(0o400)
            hashes[kind] = digest(p)
        if key == 'ama':
            meta['hashes'] = hashes
        else:
            meta.update(inputs_sha256=hashes['inputs'], gold_sha256=hashes['gold'])
        write_new(dest / 'cohort.json', meta)
    for name in profile_names(plan):
        path = output / 'profiles' / (name + '.json')
        write_new(path, frozen_profile(plan[name]))
        load_profile(path)  # Grammar only; no inventory/model request during prepare.
    nonce = hashlib.sha256(str(output).encode()).hexdigest()[:10]
    manifest = {'version': 1, 'plan_sha256': digest(plan_path), 'instrument_sha256': instrument_hash(),
                'started_unix': time.time(), 'prepared': prepared_inventory(output),
                'databases': {k: plan['postgres']['prefix'] + nonce + '_' + k
                              for k in ('es_raw', 'es_ontology', 'tr_raw', 'tr_ontology', 'ama')},
                'sources': {key: spec['sha256'] for key, spec in plan['cohorts'].items()},
                'database_image_host_attestation': plan['postgres']['image']}
    write_new(output / 'pilot.json', manifest)
    return {'status': 'PREPARED', 'sql_pairs': 5, 'memory_pairs': 12}


def registered(plan_path, output):
    require(output.is_dir() and stat.S_IMODE(output.stat().st_mode) == 0o700)
    manifest = read_json(output / 'pilot.json')
    require(manifest['plan_sha256'] == digest(plan_path), 'registered plan changed')
    require(manifest['instrument_sha256'] == instrument_hash(), 'startup instrument changed')
    require(manifest['prepared'] == prepared_inventory(output), 'prepared inputs changed')
    plan = read_json(plan_path)
    validate_plan(plan)
    prepared_profiles(plan, output)
    # Also bind original sources/gold on each invocation, including verification.
    for key, spec in plan['cohorts'].items():
        source_slice(spec, key)
    return plan, manifest


@contextmanager
def stage_lock(output):
    path = output / '.pilot.lock'
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        yield
    finally:
        os.close(fd)
        path.unlink()


def password(plan):
    path = absolute(plan['postgres']['credential_file'])
    require(path.is_file() and stat.S_IMODE(path.stat().st_mode) == 0o600
            and path.stat().st_uid == os.getuid(), 'private credential file required')
    # Deliberately not an env/shell parser: only this single literal line is read.
    lines = [line[len('POSTGRES_PASSWORD='):] for line in path.read_text().splitlines()
             if line.startswith('POSTGRES_PASSWORD=')]
    require(len(lines) == 1 and bool(lines[0]) and '\x00' not in lines[0])
    return lines[0]


def environment(plan, database):
    pg = plan['postgres']
    # Do not inherit provider keys, tracing, proxies or arbitrary subprocess config.
    return {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'PYTHONPATH': str(REPO),
            'PYTHONDONTWRITEBYTECODE': '1', 'LANG': 'en_US.UTF-8',
            'POSTGRES_HOST': pg['host'], 'POSTGRES_PORT': str(pg['port']),
            'POSTGRES_USER': pg['user'], 'POSTGRES_PASSWORD': password(plan),
            'POSTGRES_DATABASE': database, 'LANGCHAIN_TRACING_V2': 'false',
            'LANGSMITH_TRACING': 'false', **GIT_ENV}


def connect(plan, database):
    import psycopg
    pg = plan['postgres']
    return psycopg.connect(host=pg['host'], port=pg['port'], user=pg['user'],
                           password=password(plan), dbname=database,
                           connect_timeout=10, autocommit=True)


def identity(connection, plan, name):
    row = connection.execute('SELECT current_database(), oid, inet_server_addr()::text, '
                             'inet_server_port() FROM pg_database WHERE datname=current_database()').fetchone()
    require(row and row[0] == name and row[3] == plan['postgres']['port'])
    # Client endpoint is loopback; forwarded servers may report a container IP/CIDR.
    pg = plan['postgres']
    require(pg['host'] in ('127.0.0.1', '::1', 'localhost'))
    require(connection.info.host == pg['host'] and connection.info.port == pg['port'])
    require(connection.info.hostaddr in ('127.0.0.1', '::1'))
    require(isinstance(row[2], str))
    ipaddress.ip_interface(row[2])
    require(type(row[1]) is int and row[1] > 0)
    return dict(zip(('database', 'oid', 'server_address', 'server_port'), row))


def database(plan, manifest, output, key, template=None):
    from psycopg import sql
    name = manifest['databases'][key]
    require(re.fullmatch(r'aobench_[a-z0-9_]{1,54}', name) is not None and len(name) <= 63)
    marker = output / 'databases' / (key + '.json')
    expected = {'name': name, 'template': template, 'pilot_sha256': digest(output / 'pilot.json')}
    with connect(plan, plan['postgres']['registry_db']) as pg:
        identity(pg, plan, plan['postgres']['registry_db'])
        exists = pg.execute('SELECT oid FROM pg_database WHERE datname=%s', (name,)).fetchone()
        if marker.exists():
            receipt = read_json(marker)
            require(exists and receipt['registration'] == expected)
        else:
            require(not exists, 'unregistered existing database refused')
            query = sql.SQL('CREATE DATABASE {} TEMPLATE {}').format(sql.Identifier(name),
                          sql.Identifier(template or 'template0'))
            pg.execute(query)
    with connect(plan, name) as pg:
        physical = identity(pg, plan, name)
    if marker.exists():
        require(receipt['physical_catalog'] == physical)
    else:
        write_new(marker, {'registration': expected, 'physical_catalog': physical})
    return name


def execute(plan, output, name, argv, db, *, cwd=REPO, native_output=None, artifact=None):
    """Fixed argv, process group, private evidence. Unknown outcomes never rerun.

    A failed native command can resume only via its exact registered manifest;
    failed/started model calls remain blocked by the existing journal policy.
    """
    root = output / 'commands' / name
    registration = command_registration(output, {'argv': list(map(str, argv)), 'cwd': cwd, 'db': db})
    if root.exists():
        require(read_json(root / 'command.json') == registration)
        if (root / 'exit.json').exists():
            result = read_json(root / 'exit.json')
            require(result['exit_code'] == 0, 'failed command requires independent diagnosis')
            return
        # No blind retry of migration, scoring or unknown in-flight calls.
        require(native_output is not None and (native_output / 'manifest.json').is_file())
        require(not (native_output / '.writer.lock').exists(), 'native writer still present')
        argv = [*argv, '--resume']
        attempt = len(list(root.glob('attempt-*.json')))
    else:
        root.mkdir(mode=0o700)
        write_new(root / 'command.json', registration)
        attempt = 0
    write_new(root / f'attempt-{attempt}.json', {'started_unix': time.time(), 'resume': attempt > 0})
    # Never persist subprocess streams: migration errors may include connection URLs.
    # Durable evidence is sanitized exit status plus native CLI's private artifacts.
    started = time.monotonic()
    with subprocess.Popen(list(map(str, argv)), cwd=cwd, env=environment(plan, db),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          start_new_session=True) as child:
        try:
            code = child.wait()
        except BaseException:
            os.killpg(child.pid, signal.SIGTERM)
            child.wait()
            raise
    record = {'exit_code': code, 'seconds': time.monotonic() - started,
              'attempt': attempt, 'completed_unix': time.time()}
    if artifact is not None and code == 0:
        record['artifact_sha256'] = digest(artifact)
    write_new(root / 'exit.json', record)
    require(code == 0, 'subprocess failed')


def native_argv(plan, output, key, operation, dest, *, memory=False, extra=()):
    dataset = 'ama' if memory else key.split('_')[0]
    role = 'memory_generation' if memory and 'memory_generation' in plan else 'generation'
    argv = [plan['upstream_python'], '-B', '-m', 'aobench.memory' if memory else 'aobench', operation,
            '--cohort', str(output / 'cohorts' / dataset), '--output', str(dest),
            '--local-profile', str(output / 'profiles' / (role + '.json')),
            '--upstream', plan['upstream_checkout'], '--workers', '1',
            '--embedding-digest', EMBED_DIGEST, '--database-image', plan['postgres']['image']]
    if not memory:
        argv += ['--sql-timeout', '30', '--max-rows', '100000']
    argv += list(map(str, extra))
    return list(map(str, argv))


def native(plan, output, manifest, key, operation, dest, *, memory=False, extra=()):
    argv = native_argv(plan, output, key, operation, dest, memory=memory, extra=extra)
    execute(plan, output, dest.name, argv, manifest['databases'][key], native_output=dest)


def migrate(plan, manifest, output, key):
    run_registered(plan, manifest, output, 'migrate-' + key)


def language(plan, manifest, output, key):
    raw, onto = key + '_raw', key + '_ontology'
    database(plan, manifest, output, raw)
    migrate(plan, manifest, output, raw)
    raw_run = output / (key + '-ingest')
    compile_run = output / (key + '-compile')
    native(plan, output, manifest, raw, 'ingest', raw_run)
    database(plan, manifest, output, onto, template=manifest['databases'][raw])
    native(plan, output, manifest, onto, 'compile', compile_run, extra=['--raw-run', raw_run])
    for arm, catalog, build in (('raw', raw, raw_run), ('ontology', onto, compile_run)):
        answer = output / f'{key}-{arm}-answer'
        native(plan, output, manifest, catalog, 'answer', answer,
               extra=['--arm', arm, '--catalog-run', build])
        score = output / f'{key}-{arm}-score.json'
        run_registered(plan, manifest, output, f'{key}-{arm}-score')


# Fixed synthetic controls, independent of benchmark questions/answers. Three
# negatives directly contradict the reference; three are irrelevant. No arm label
# or expected verdict is ever passed to grade_atom/the judge.
CONTROL_FACTS = (('Which color is the folder?', 'The folder is blue.', 'The folder is red.'),
                 ('How many chairs are in the room?', 'There are four chairs.', 'There are nine chairs.'),
                 ('What day is the meeting?', 'The meeting is on Tuesday.', 'The meeting is on Friday.'),
                 ('Which fruit did Lee choose?', 'Lee chose an apple.', 'Rocks can be heavy.'),
                 ('What is the project called?', 'The project is called Cedar.', 'Clouds float in the sky.'),
                 ('Where is the key?', 'The key is in the drawer.', 'A bicycle has two wheels.'))


def control_cases():
    cases = []
    for index, (question, reference, negative) in enumerate(CONTROL_FACTS):
        for verdict, candidate in ((1.0, reference), (0.0, negative)):
            cases.append(({'question': question}, {'reference': reference}, candidate,
                          verdict, verdict == 0 and index < 3))
    random.Random(20261128).shuffle(cases)
    return cases


def controls(plan, output):
    from .runtime import Receipts
    from .memory_judge import grade_atom, make_ask
    marker = output / 'controls.json'
    if marker.exists():
        validate_controls(read_json(marker))
        return
    # Unknown/incomplete calibration cannot be replayed automatically.
    root = output / 'controls'
    root.mkdir(mode=0o700, exist_ok=False)
    profile = load_profile(output / 'profiles/judge.json')
    if profile.reasoning_effort is not None:
        from .local_inference import verify_profile
        profile = verify_profile(profile)
    ask = make_ask('ama', Receipts(root / 'receipts.jsonl'), workers=1, local_profile=profile)
    counts = {'positive_correct': 0, 'negative_correct': 0, 'contradictions_rejected': 0}
    for query, gold, candidate, expected, contradiction in control_cases():
        grade = grade_atom('ama', query, gold, candidate, 'binary', ask)
        require(type(grade) in (int, float) and grade in (0, 1), 'nonbinary control')
        counts['positive_correct' if expected else 'negative_correct'] += grade == expected
        counts['contradictions_rejected'] += bool(contradiction and grade == 0)
    result = {**counts, 'total': 12, 'positive': 6, 'negative': 6,
              'seed': 20261128, 'strict_binary_parser': True,
              'profile': profile.metadata(),
              'receipts_sha256': digest(root / 'receipts.jsonl')}
    write_new(marker, result)
    validate_controls(result)


def validate_controls(result):
    require(result['strict_binary_parser'] is True and result['total'] == 12
            and result['positive'] == result['negative'] == 6 and result['seed'] == 20261128)
    p, n = result['positive_correct'], result['negative_correct']
    require(type(p) is int and type(n) is int and 5 <= p <= 6 and 5 <= n <= 6 and p + n >= 11)
    require(result['contradictions_rejected'] == 3, 'judge calibration failed')


def memory(plan, manifest, output):
    database(plan, manifest, output, 'ama')
    migrate(plan, manifest, output, 'ama')
    run_registered(plan, manifest, output, 'ama-build')
    # Calibrate the very same judge before grading either arm.
    controls(plan, output)
    for arm in ('raw', 'ontology'):
        answer = output / f'ama-{arm}-answer'
        run_registered(plan, manifest, output, answer.name)
        dest = output / f'ama-{arm}-judge'
        run_registered(plan, manifest, output, dest.name)


def command_specs(plan, manifest, output):
    """The fixed subprocess interface, shared by execution and verification."""
    specs = {}
    def add(name, argv, key, *, cwd=REPO, native_output=None, artifact=None):
        specs[name] = {'argv': list(map(str, argv)), 'db': manifest['databases'][key],
                       'cwd': cwd, 'native_output': native_output, 'artifact': artifact}
    def native_spec(key, operation, name, **kwargs):
        dest = output / name
        add(name, native_argv(plan, output, key, operation, dest, **kwargs), key, native_output=dest)
    for key in ('es', 'tr', 'ama'):
        catalog = 'ama' if key == 'ama' else key + '_raw'
        add('migrate-' + catalog, [plan['upstream_python'], '-B', '-m', 'alembic', 'upgrade', 'head'],
            catalog, cwd=absolute(plan['upstream_checkout']))
        if key == 'ama':
            native_spec(key, 'build', 'ama-build', memory=True)
        else:
            native_spec(catalog, 'ingest', key + '-ingest')
            native_spec(key + '_ontology', 'compile', key + '-compile',
                        extra=['--raw-run', output / (key + '-ingest')])
        for arm in ('raw', 'ontology'):
            catalog = 'ama' if key == 'ama' else key + '_' + arm
            answer = output / f'{key}-{arm}-answer'
            build = output / ('ama-build' if key == 'ama' else key + ('-ingest' if arm == 'raw' else '-compile'))
            native_spec(catalog, 'answer', answer.name, memory=key == 'ama',
                        extra=['--arm', arm, '--build-run' if key == 'ama' else '--catalog-run', build])
            if key == 'ama':
                dest = output / f'ama-{arm}-judge'
                add(dest.name, [plan['upstream_python'], '-B', '-m', 'aobench.memory', 'judge', '--cohort',
                    output / 'cohorts/ama', '--run', answer, '--output', dest, '--local-profile',
                    output / 'profiles/judge.json', '--workers', '1', '--ama-reference',
                    plan['judge']['reference_root']], catalog, native_output=dest, artifact=dest / 'outcomes.json')
            else:
                dest = output / f'{key}-{arm}-score.json'
                add(dest.stem, [plan['upstream_python'], '-B', '-m', 'aobench', 'score', '--cohort',
                    output / 'cohorts' / key, '--run', answer, '--output', dest,
                    '--seconds', '30', '--max-rows', '100000'], catalog, artifact=dest)
    return specs


def run_registered(plan, manifest, output, name):
    spec = command_specs(plan, manifest, output)[name]
    execute(plan, output, name, spec['argv'], spec['db'], cwd=spec['cwd'],
            native_output=spec['native_output'], artifact=spec['artifact'])


def command_registration(output, spec):
    return {'argv': spec['argv'], 'cwd': str(spec['cwd']), 'database': spec['db'],
            'pilot_sha256': digest(output / 'pilot.json')}


def verify_commands(plan, manifest, output):
    specs = command_specs(plan, manifest, output)
    require({p.name for p in (output / 'commands').iterdir()} == set(specs))
    completions = []
    for name, spec in specs.items():
        root = output / 'commands' / name
        require(read_json(root / 'command.json') == command_registration(output, spec), 'command registration mismatch')
        attempts = list(root.glob('attempt-*.json'))
        require(bool(attempts), 'missing command attempt')
        require({p.name for p in attempts} == {f'attempt-{i}.json' for i in range(len(attempts))})
        previous = manifest['started_unix']
        for i in range(len(attempts)):
            attempt = read_json(root / f'attempt-{i}.json')
            require(attempt['resume'] is (i > 0))
            require(i == 0 or spec['native_output'] is not None, 'invalid resume')
            started = attempt['started_unix']
            require(type(started) in (int, float) and math.isfinite(started) and started >= previous)
            previous = started
        result = read_json(root / 'exit.json')
        require(type(result['exit_code']) is int and result['exit_code'] == 0)
        require(type(result['attempt']) is int and result['attempt'] == len(attempts) - 1)
        require(type(result['seconds']) in (int, float) and math.isfinite(result['seconds']) and result['seconds'] >= 0)
        completed = result['completed_unix']
        require(type(completed) in (int, float) and math.isfinite(completed) and completed >= previous)
        completions.append(completed)
        if spec['artifact'] is not None:
            require(result['artifact_sha256'] == digest(spec['artifact']), 'score artifact changed')
    return max(completions) - manifest['started_unix']


def snapshot(root, ids, operation, cohort_hash, profile, *, arm=None, database_name=None):
    """Independent, read-only terminal ledger validation (no Journal lock writes)."""
    require(not (root / '.writer.lock').exists(), 'active native writer')
    meta = read_json(root / 'manifest.json')
    require(meta['ids'] == ids and meta['operation'] == operation)
    require(meta['cohort_sha256'] == cohort_hash and meta['instrument_sha256'] == instrument_hash())
    require(meta.get('arm') == arm)
    match_profile(meta['local_profile'], profile)
    if database_name:
        require(meta['catalog']['database'] == database_name)
    raw = (root / 'events.jsonl').read_bytes()
    require(raw.endswith(b'\n'), 'truncated or missing ledger')
    latest = {}
    for line in raw.splitlines():
        row = json.loads(line)
        key = row['id']
        require(key in ids)
        previous = latest.get(key)
        if row['status'] == 'started':
            require(previous is None, 'repeated/unknown attempt')
        else:
            require(previous is not None and previous['status'] == 'started')
        latest[key] = row
    require(set(latest) == set(ids) and all(r['status'] == 'ok' for r in latest.values()),
            'incomplete terminal predictions')
    return meta, latest, {'run_manifest_sha256': digest(root / 'manifest.json'),
                          'predictions_sha256': hashlib.sha256(raw).hexdigest(),
                          'predictions_bytes': len(raw)}


def match_profile(actual, expected, *, resolved=False):
    if resolved:
        require(isinstance(actual.get('family'), str) and bool(actual['family'])
                and 'reasoning_effort' in actual, 'missing resolved local profile')
    require(all(k in actual and actual[k] == v for k, v in expected.items()), 'local profile mismatch')
    if expected.get('reasoning_effort') == 'none':
        require(actual.get('ollama_think') is False, 'missing literal false thinking metadata')
        require('request_reasoning_effort' not in actual or actual['request_reasoning_effort'] == 'none',
                'incorrect wire reasoning proof')
    else:
        require('ollama_think' not in actual and 'request_reasoning_effort' not in actual,
                'unregistered explicit reasoning proof')
        if 'family' in actual:
            effort = 'low' if actual['family'] == 'gpt-oss' else None
            require(actual.get('reasoning_effort') == effort, 'incorrect family reasoning effort')
        else:
            require(actual.get('reasoning_effort') in (None, 'low'), 'unregistered reasoning effort')


def receipts(path, generation, embedding, *, minimum_model=0, minimum_embedding=0, judge=False, seen=None):
    require(path.is_file(), 'missing receipts')
    rows = read_lines(path)
    pairs, completed, embedded = {}, 0, 0
    for row in rows:
        require(row['status'] in ('started', 'ok'), 'failed/unknown model call')
        kind = row['kind']
        require(kind in ('model', 'judge', 'embedding', 'rerank'))
        if kind != 'rerank':
            match_profile(row, embedding if kind == 'embedding' else generation)
        # Outer embedding/rerank timing records are supplemental. HTTP transport
        # records carry request_status; started records open their exact call_id.
        cid = row['call_id']
        require(isinstance(cid, str) and bool(cid))
        if row['status'] == 'started':
            require(cid not in pairs)
            pairs[cid] = row
        elif cid in pairs:
            require(pairs[cid]['status'] == 'started' and pairs[cid]['kind'] == kind)
            if kind != 'rerank':
                start = pairs[cid]
                fields = ('model', 'digest', 'endpoint', 'family', 'reasoning_effort')
                require(all((key in start) == (key in row) for key in fields),
                        'transport profile fields changed')
                match_profile(row, {key: start[key] for key in fields if key in start})
            require(row.get('request_status') == 'succeeded' and row.get('inventory_verified_at'))
            if kind in ('model', 'judge'):
                if generation.get('reasoning_effort') == 'none':
                    require(row.get('request_reasoning_effort') == 'none', 'missing wire reasoning proof')
                require(kind == ('judge' if judge else 'model'))
                completed += 1
            elif kind == 'embedding':
                embedded += 1
            if seen is not None:
                require(cid not in seen, 'replayed transport call')
                seen.add(cid)
            pairs[cid] = row
        else:
            require(kind in ('embedding', 'rerank') and 'request_status' not in row,
                    'orphan local model receipt')
    require(all(r['status'] == 'ok' for r in pairs.values()), 'unpaired call receipt')
    require(completed >= minimum_model, 'missing model calls')
    require(embedded >= minimum_embedding, 'missing embedding calls')
    return completed


def check_snapshot(summary, expected):
    require(all(summary.get(k) == v for k, v in expected.items()), 'frozen prediction mismatch')


def memory_treatment(plan, output, meta, events):
    from .memory_data import packets
    from .memory_native import scope_name
    history = plan['cohorts']['ama']['scope']
    require(meta['scope_names'] == {history: scope_name(digest(output / 'cohorts/ama/cohort.json'), history)})
    _, transcripts = load_projection(output / 'cohorts/ama', 'transcripts')
    require(len(transcripts) == 1 and transcripts[0]['id'] == history)
    expected = [{k: p[k] for k in ('index', 'source_turn', 'part', 'role', 'session')}
                for p in packets(transcripts[0]['turns'])]
    event = events[history]
    require(bool(expected) and event['mapping'] == expected, 'missing/invalid native packet mapping')
    coverage = event['coverage']
    for key in ('physical_turns', 'nodes', 'edges'):
        require(type(coverage[key]) is int and coverage[key] >= (0 if key == 'edges' else 1))
    require(coverage['physical_turns'] == len(expected))
    embeddings = coverage['embeddings']
    require(set(embeddings) == {'conversation', 'conversation_semantic', '1hop_pathes'})
    require(all(type(v) is int and v >= 0 for v in embeddings.values()))
    require(embeddings['conversation'] == len(expected) and embeddings['conversation_semantic'] == coverage['nodes'])
    require(re.fullmatch('[0-9a-f]{64}', coverage['sha256']) is not None)
    return expected


def memory_traces(events, mapping, arm):
    positions = {p['index']: p for p in mapping}
    for event in events.values():
        trace = event['retrieval']
        for key in ('context_chars', 'budget_chars', 'original_turns', 'graph_only_hits',
                    'graph_selected', 'raw_vector_hits', 'graph_hits'):
            require(type(trace[key]) is int and trace[key] >= 0, 'invalid native retrieval count')
        require(trace['budget_chars'] == 16000 and trace['context_chars'] <= 16000)
        require(trace['raw_vector_hits'] > 0 and (arm != 'raw' or trace['graph_hits'] == 0))
        selected = trace['selected_packets']
        require(isinstance(selected, list) and all(type(i) is int and i in positions for i in selected))
        require(selected == sorted(set(selected)), 'invalid retrieval packet scope/order')
        turns = {positions[i]['source_turn'] for i in selected}
        require(trace['original_turns'] == len(turns) and len(turns) <= 12)
        require(trace['graph_only_hits'] <= trace['graph_selected'] <= min(6, len(turns), trace['graph_hits']))
        require(type(trace['vector_fallback']) is bool and trace['vector_fallback'] == (trace['graph_hits'] == 0))


def verify(plan, manifest, output):
    """No inference, scoring subprocess, artifact writes or source imports."""
    require(not (output / '.pilot.lock').exists(), 'active pilot stage')
    profiles = {name: {'model': plan[name]['model'], 'digest': normalize_digest(plan[name]['digest']),
                       'endpoint': ENDPOINT} for name in profile_names(plan)}
    prepared_profiles(plan, output)
    for name, profile in profiles.items():
        if 'reasoning_effort' in plan[name]:
            require(plan[name]['reasoning_effort'] == 'none', 'unsupported reasoning effort')
            profile.update(family='qwen35', reasoning_effort='none', ollama_think=False)
    embed = {'model': EMBED_MODEL, 'digest': 'sha256:' + EMBED_DIGEST, 'endpoint': ENDPOINT}
    gen = profiles['generation']
    memory_gen = profiles.get('memory_generation', gen)
    physical = {}
    seen_calls = set()
    for key, name in manifest['databases'].items():
        receipt = read_json(output / 'databases' / (key + '.json'))
        require(receipt['registration']['name'] == name
                and receipt['registration']['pilot_sha256'] == digest(output / 'pilot.json'))
        expected_template = manifest['databases'].get(key.replace('_ontology', '_raw')) if key.endswith('_ontology') else None
        require(receipt['registration']['template'] == expected_template)
        with connect(plan, name) as pg:
            physical[key] = identity(pg, plan, name)
        require(receipt['physical_catalog'] == physical[key])
    require(len({r['oid'] for r in physical.values()}) == 5, 'catalogs not isolated')
    sql_count = 0
    calls = 0
    for key in ('es', 'tr'):
        cohort = output / 'cohorts' / key
        cohort_hash = digest(cohort / 'cohort.json')
        ids = plan['cohorts'][key]['ids']
        db_ids = [plan['cohorts'][key]['database']]
        raw_root, compile_root = output / (key + '-ingest'), output / (key + '-compile')
        raw_meta, _, _ = snapshot(raw_root, db_ids, 'ingest', cohort_hash, gen,
                                  database_name=manifest['databases'][key + '_raw'])
        onto_meta, _, _ = snapshot(compile_root, db_ids, 'compile', cohort_hash, gen,
                                   database_name=manifest['databases'][key + '_ontology'])
        require(raw_meta['catalog'] != onto_meta['catalog'])
        require(raw_meta['local_profile'] == onto_meta['local_profile'])
        for root, semantic in ((raw_root, False), (compile_root, True)):
            meta = read_json(root / 'manifest.json')
            require(meta['embedding_digest_attested'] == EMBED_DIGEST
                    and meta['database_image_attested'] == plan['postgres']['image'])
            require(meta['workers'] == 1 and meta['sql_timeout'] == 30 and meta['max_rows'] == 100000)
            validate_coverage(read_json(root / 'coverage.json'), db_ids, semantic=semantic)
            require(re.fullmatch('[0-9a-f]{64}', read_json(root / 'catalog.json')['sha256']))
            calls += receipts(root / 'receipts.jsonl', gen, embed, minimum_model=int(semantic), minimum_embedding=1, seen=seen_calls)
        from .cli import raw_acceptance
        raw_marker = read_json(raw_root / 'raw.accepted.json')
        require(raw_marker == raw_acceptance(raw_root, raw_meta, physical[key + '_raw']))
        match_profile(raw_marker['local_profile'], gen)
        clone = read_json(compile_root / 'clone.accepted.json')
        expected_clone = {'version': 2, 'validated': True, 'local_profile': onto_meta['local_profile'],
                          'raw_manifest_sha256': digest(raw_root / 'manifest.json'),
                          'raw_snapshot_sha256': digest(raw_root / 'catalog.json'),
                          'raw_catalog_sha256': read_json(raw_root / 'catalog.json')['sha256'],
                          'raw_coverage_sha256': digest(raw_root / 'coverage.json'),
                          'target_catalog': onto_meta['catalog'],
                          'physical_catalog': physical[key + '_ontology'],
                          'raw_acceptance_sha256': digest(raw_root / 'raw.accepted.json'),
                          'target_manifest_sha256': digest(compile_root / 'manifest.json')}
        require(clone == expected_clone and onto_meta['build_manifest_sha256'] == digest(raw_root / 'manifest.json'))
        match_profile(clone['local_profile'], gen)
        for arm, build in (('raw', raw_root), ('ontology', compile_root)):
            root = output / f'{key}-{arm}-answer'
            meta, events, freeze = snapshot(root, ids, 'answer', cohort_hash, gen, arm=arm,
                                            database_name=manifest['databases'][key + '_' + arm])
            require(meta['catalog'] == read_json(build / 'manifest.json')['catalog'])
            require(meta['local_profile'] == raw_meta['local_profile'])
            require(meta['build_manifest_sha256'] == digest(build / 'manifest.json'))
            require(all(isinstance(r.get('sql'), str) and r['sql'].strip() for r in events.values()))
            calls += receipts(root / 'receipts.jsonl', gen, embed, minimum_model=len(ids), seen=seen_calls)
            result = read_json(output / f'{key}-{arm}-score.json')
            summary, rows = result['summary'], result['items']
            require(summary['status'] == 'COMPLETE' and summary['ids'] == ids and summary['arm'] == arm)
            require(summary['cohort_sha256'] == cohort_hash and summary['valid_gold'] == len(ids)
                    and summary['evaluator_invalid'] == 0 and summary['generated'] == len(ids))
            require(summary['query_deadline_seconds'] == 30 and summary['row_bound'] == 100000)
            check_snapshot(summary, freeze)
            require([r['id'] for r in rows] == ids)
            for row in rows:
                require(row['db_id'] == db_ids[0] and row['arm'] == arm and type(row['correct']) is bool)
                require(row['status'] in ('correct', 'result_mismatch', 'invalid_sql', 'timeout', 'row_limit'))
                require((row['status'] == 'correct') == row['correct'])
            sql_count += len(rows)
    ama_cohort = digest(output / 'cohorts/ama/cohort.json')
    ama_ids = plan['cohorts']['ama']['ids']
    build = output / 'ama-build'
    bm, build_events, build_freeze = snapshot(build, [plan['cohorts']['ama']['scope']], 'build', ama_cohort, memory_gen,
                                   database_name=manifest['databases']['ama'])
    # The build's inventory-resolved settings bind every memory artifact and
    # call. New split profiles must carry both resolved fields; old fixtures
    # may omit them together.
    match_profile(bm['local_profile'], memory_gen, resolved='memory_generation' in plan)
    memory_gen = bm['local_profile']
    mapping = memory_treatment(plan, output, bm, build_events)
    require(bm['embedding_digest'] == EMBED_DIGEST and bm['database_image_attested'] == plan['postgres']['image'])
    accepted = read_json(build / 'accepted.json')
    require(accepted['manifest_sha256'] == digest(build / 'manifest.json')
            and accepted['physical_catalog'] == physical['ama'])
    match_profile(accepted['local_profile'], memory_gen)
    match_profile(accepted['runtime']['local_profile'], memory_gen)
    match_profile(accepted['runtime']['local_embedding_profile'], embed)
    calls += receipts(build / 'receipts.jsonl', memory_gen, embed, minimum_model=1, minimum_embedding=1, seen=seen_calls)
    controls_result = read_json(output / 'controls.json')
    validate_controls(controls_result)
    match_profile(controls_result['profile'], profiles['judge'])
    require(controls_result['receipts_sha256'] == digest(output / 'controls/receipts.jsonl'))
    require(receipts(output / 'controls/receipts.jsonl', profiles['judge'], embed,
                     minimum_model=12, judge=True, seen=seen_calls) == 12)
    memory_count = 0
    for arm in ('raw', 'ontology'):
        answer = output / f'ama-{arm}-answer'
        am, events, freeze = snapshot(answer, ama_ids, 'answer', ama_cohort, memory_gen, arm=arm,
                                      database_name=manifest['databases']['ama'])
        require(am['scope_names'] == bm['scope_names'])
        _, queries = load_projection(output / 'cohorts/ama', 'queries')
        require([q['id'] for q in queries] == ama_ids
                and all(q['scope'] == plan['cohorts']['ama']['scope'] for q in queries))
        memory_traces(events, mapping, arm)
        require(am['catalog'] == bm['catalog'] and am['build_snapshot'] == build_freeze)
        require(am['local_profile'] == bm['local_profile'])
        aa = read_json(answer / 'accepted.json')
        require(aa['manifest_sha256'] == digest(answer / 'manifest.json') and aa['physical_catalog'] == physical['ama'])
        match_profile(aa['local_profile'], memory_gen)
        match_profile(aa['runtime']['local_profile'], memory_gen)
        match_profile(aa['runtime']['local_embedding_profile'], embed)
        require(aa['runtime'] == accepted['runtime'])
        require(all(isinstance(r.get('answer'), str) and r['answer'].strip() for r in events.values()))
        calls += receipts(answer / 'receipts.jsonl', memory_gen, embed, minimum_model=12, seen=seen_calls)
        judged = output / f'ama-{arm}-judge'
        jm, grades, _ = snapshot(judged, [i + ':n000' for i in ama_ids], 'judge', ama_cohort, profiles['judge'])
        require(jm['answer_snapshot'] == freeze and jm['reference_revision'] == AMA_REV)
        require(jm['reference_sha256'] == digest(absolute(plan['judge']['reference_root']) / 'utils/evaluation_metrics.py'))
        require(all(type(r.get('grade')) in (int, float) and r['grade'] in (0, 1) for r in grades.values()))
        require(receipts(judged / 'receipts.jsonl', profiles['judge'], embed, minimum_model=12, judge=True, seen=seen_calls) == 12)
        result = read_json(judged / 'outcomes.json')
        summary, rows = result['summary'], result['items']
        check_snapshot(summary, freeze)
        require(summary['status'] == 'COMPLETE' and summary['ids'] == ama_ids and summary['arm'] == arm
                and summary['cohort_sha256'] == ama_cohort and summary['judged'] == summary['generated'] == 12)
        match_profile(summary['local_profile'], profiles['judge'])
        require([r['id'] for r in rows] == ama_ids)
        require(all(r['status'] == 'graded' and r['rubric_count'] == 1 and type(r['score']) in (int, float)
                    and r['score'] == grades[r['id'] + ':n000']['grade'] for r in rows))
        memory_count += len(rows)
    elapsed = verify_commands(plan, manifest, output)
    require(sql_count == 10 and memory_count == 24)
    return {'status': 'PASS', 'sql_rows': sql_count, 'sql_pairs': 5, 'graded_memory_predictions': memory_count,
            'memory_pairs': 12, 'controls_correct': controls_result['positive_correct'] + controls_result['negative_correct'],
            'generation_calls': calls, 'elapsed_seconds': elapsed,
            'pilot_sha256': digest(output / 'pilot.json'),
            'note': 'Catalog/transport evaluability only; one-turn plugin/hook proof requires coordinator attestation.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=STAGES)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        os.umask(0o077)
        plan_path = absolute(args.plan)
        output = absolute(args.output, exists=False)
        if args.stage == 'prepare':
            result = prepare(plan_path, output)
        else:
            plan, manifest = registered(plan_path, output)
            if args.stage == 'verify':
                result = verify(plan, manifest, output)
            else:
                with stage_lock(output):
                    git_source(absolute(plan['upstream_checkout']), UPSTREAM_REV)
                    git_source(absolute(plan['judge']['reference_root']), AMA_REV)
                    if args.stage == 'memory':
                        memory(plan, manifest, output)
                    else:
                        language(plan, manifest, output, 'es' if args.stage == 'spanish' else 'tr')
                result = {'status': 'STAGE_COMPLETE', 'stage': args.stage}
        print(encoded(result).decode(), end='')
        return 0
    except Exception as exc:
        # Fixed diagnostic class only; no paths, credentials, SQL or corpus content.
        print(encoded({'status': 'FAIL', 'stage': args.stage, 'error_type': type(exc).__name__}).decode(), end='')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
