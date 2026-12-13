"""Evaluator-only frozen UC-04 inputs. Gold never crosses the runtime boundary."""
from __future__ import annotations

import copy
from ...shared.crypto_utils import digest
from .claim_extraction import extract_numbers

def article_for(case, sources):
    article = copy.deepcopy(case.get('article') or {
        'title': 'Ca kiểm chứng UC-04', 'excerpt': '',
        'content': [{'heading': 'Khẳng định cần kiểm', 'paragraphs': [case['text']], 'list': [], 'table': []}],
    })
    article.update(id='uc04-' + case['id'], contentVersion=1,
                   sourceIds=[s['id'] for s in sources], evidenceSources=copy.deepcopy(sources))
    return article


def at_path(article, path):
    value = article
    for part in path.split('.'):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def fact(text, path, verdict=None, action=None, *, start=0):
    return {'text': text, 'path': path, 'start': start, 'end': start + len(text),
            'expectedVerdict': verdict, 'expectedAction': action,
            'numbers': extract_numbers(text)}


def gold_facts(case):
    return case.get('goldFacts') or [fact(case['text'], 'content.0.paragraphs.0',
                                       case['expectedVerdict'], case['expectedAction'])]


def validate_cases(cases, bank):
    if not cases or len({c['id'] for c in cases}) != len(cases):
        raise ValueError('Empty or duplicate UC-04 cases')
    for case in cases:
        if not set(case['sourceIds']) <= bank.keys():
            raise ValueError('Unknown UC-04 source')
        article = article_for(case, [])
        for f in gold_facts(case):
            if (not f['text'] or at_path(article, f['path'])[f['start']:f['end']] != f['text']
                    or f['expectedVerdict'] not in {'supported', 'contradicted', 'unverifiable'}
                    or not isinstance(f['numbers'], list)
                    or any(not isinstance(n, str) or not n or n not in f['text'] for n in f['numbers'])):
                raise ValueError('Invalid UC-04 gold fact span')


def load_suite(suite, gold_path=None, evidence_path=None):
    from .miniweb_eval_dataset import load_miniweb
    adapted = load_miniweb()
    bank = {s['id']: s for s in adapted['sources']}
    cases = adapted['cases']
    validate_cases(cases, bank)
    metadata = {**adapted['metadata'], 'name': 'miniweb-claims-40'}
    return {'cases': cases, 'sources': bank, 'revisions': {}, 'metadata': metadata,
            'datasetHash': digest({'cases': cases, 'metadata': metadata}, sort_keys=True),
            'sourceHash': digest(bank, sort_keys=True)}
