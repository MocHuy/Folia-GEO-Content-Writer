"""Evaluator-only access to the active miniweb suites."""
from .miniweb_eval_dataset import load_miniweb
from .source_retrieval import snapshot

def load_uc02():
    data = load_miniweb()
    return data, [snapshot(s) for s in data['sources']], data['metadata']['manifestHash']

def load_uc04():
    data = load_miniweb()
    corpus = {'sources': data['sources'], 'caseSources': {c['id']: c['sourceIds'] for c in data['cases']}}
    return data['cases'], corpus, [snapshot(s) for s in data['sources']]
