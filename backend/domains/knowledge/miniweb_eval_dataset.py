"""Evaluator-only snapshot adapter. Runtime receives an explicit source projection."""
import hashlib
import json

from ...paths import ROOT
from .source_retrieval import source_data, snapshot

DIRECTORY = ROOT / 'evals/knowledge/miniweb'


def runtime_source(source):
    projected = source_data(source)
    if projected['origin'] != 'web':
        # Fixture provenance URLs are not fetchable web evidence. Cite their IDs,
        # matching the runtime's local-source citation contract.
        projected['originalUrl'] = None
        projected['domain'] = 'local'
    return projected


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def file_hash(path):
    return 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()


def matches_file_hash(path, expected):
    data = path.read_bytes()
    lf = data.replace(b'\r\n', b'\n')
    return any('sha256:' + hashlib.sha256(value).hexdigest() == expected
               for value in (data, lf, lf.replace(b'\n', b'\r\n')))


def load_miniweb():
    metadata = read(DIRECTORY / 'manifest-lock.json')
    manifest_path = ROOT / metadata['manifestPath']
    if not matches_file_hash(manifest_path, metadata['manifestHash']):
        raise ValueError('Miniweb snapshot changed; review specs and rebuild evals.')
    if not matches_file_hash(DIRECTORY / 'specs.json', metadata['specHash']):
        raise ValueError('Miniweb annotation specs changed; rebuild evals.')
    sources = [runtime_source(s) for s in read(manifest_path)['sources']]
    bank = {s['id']: s for s in sources}
    if len(bank) != len(sources):
        raise ValueError('Duplicate miniweb source ID')
    dataset = read(DIRECTORY / 'uc02.json')
    gold = read(DIRECTORY / 'uc04.json')
    for rows, field in [(dataset['questions'], 'goldEvidence'), (gold['cases'], 'referenceEvidence')]:
        if len({r['id'] for r in rows}) != len(rows):
            raise ValueError('Duplicate miniweb case ID')
        for row in rows:
            pool = row.get('sourcePoolIds', row.get('sourceIds', list(bank)))
            if not set(pool) <= bank.keys() or not set(row.get('goldSourceIds', [])) <= set(pool):
                raise ValueError('Unknown miniweb pool source')
            for ref in row.get(field, []) + row.get('contextEvidence', []):
                source = bank[ref['sourceId']]
                if (ref['sourceId'] not in pool or not ref['quote']
                        or not 0 <= ref['start'] < ref['end'] <= len(source['content'])
                        or source['content'][ref['start']:ref['end']] != ref['quote']
                        or ref['url'] != source['originalUrl']
                        or ref['contentHash'] != 'sha256:' + hashlib.sha256(source['content'].encode()).hexdigest()):
                    raise ValueError('Invalid miniweb gold evidence')
                frozen = snapshot(source)
                chunk = next((c for c in frozen['chunks'] if c['id'] == ref['chunkId']), None)
                if (frozen['snapshotId'] != ref['snapshotId'] or chunk is None
                        or chunk['quote'] != ref['chunkQuote']
                        or not chunk['start'] <= ref['start'] < ref['end'] <= chunk['end']):
                    raise ValueError('Miniweb chunk identity changed')
    public = [{k: q[k] for k in ('id', 'question', 'sourcePoolIds') if k in q} for q in dataset['questions']]
    if read(DIRECTORY / 'questions.public.json') != public:
        raise ValueError('Miniweb public question projection changed')
    metadata = {**metadata, 'hashes': {p.name: file_hash(p) for p in
                (DIRECTORY / 'uc02.json', DIRECTORY / 'uc04.json', manifest_path)}}
    return {**dataset, 'metadata': metadata, 'sources': sources, 'cases': gold['cases']}
