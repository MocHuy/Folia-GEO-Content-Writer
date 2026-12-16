"""Offline tests for versioned citation repair, not live-model accuracy."""
import copy

import pytest

from backend.agent import workflow
from backend.agent.content import begin, claim, content_hash, evidence_hash, touch
from backend.domains.editorial.citation_repair import repair_citation_bindings
from backend.tests.agent.test_supplemental_research import source


PATH = 'content.0.paragraphs.0'
QUESTION = 'Đất trong chậu đã khô chưa?'
ANSWER = 'Đất dưới mặt chậu vẫn ẩm. [1]'


def prepare(*tiers, numerical=False, followup=''):
    text = ANSWER.removesuffix(' [1]') if not numerical else 'Tai nghe Alpha phát nhạc liên tục 8 giờ.'
    sources = [source(f's{i}', quote=text + f' Ghi chú từ bên {i}.', tier=tier)
               for i, tier in enumerate(('C', *tiers))]
    original = text + ' [1]' + followup
    article = {'id': 'article', 'title': 'Kiểm tra trước khi tưới', 'status': 'checking', 'stageIndex': 1,
               'engine': 'ai', 'writerContractVersion': 1, 'contentVersion': 0,
               'content': [{'heading': QUESTION, 'paragraphs': [original]}],
               'faq': [{'question': QUESTION, 'answer': original}], 'excerpt': '',
               'sourceIds': [s['id'] for s in sources], 'evidenceSources': sources,
               'citations': [{'location': PATH, 'sourceId': sources[0]['id'], 'chunkId': sources[0]['chunks'][0]['id']}]}
    touch(article)
    report = begin(article)
    rows = [{'sourceId': s['id'], 'evidenceId': s['chunks'][0]['id'], 'quote': s['chunks'][0]['quote'],
             'relation': 'entails', 'checks': dict.fromkeys(('subject', 'predicate', 'quantity', 'scope'), True)}
            for s in sources[1:]]
    unit = next(u for u in report['units'] if u['path'] == PATH + '.sentence.0')
    claims = [{**claim(unit), 'location': {'path': unit['path']}, 'checked': True,
               'abstainReason': 'citation_mismatch', 'evidenceAssessment': {'items': rows}}]
    report.update(phase='complete', complete=True, claims=claims,
                  classifications={u['id']: {'kind': 'claim' if u is unit else 'non_claim',
                                             'claimIds': [claims[0]['id']] if u is unit else []}
                                   for u in report['units']})
    article['claims'] = copy.deepcopy(claims)
    return article


def test_repair_preserves_text_and_old_citations_and_updates_visible_faq():
    article = prepare('C')
    before = copy.deepcopy(article)
    assert repair_citation_bindings(article) == 1
    assert article['content'][0]['paragraphs'] == [ANSWER + ' [2]']
    assert article['faq'][0]['answer'] == ANSWER + ' [2]'
    assert article['citations'][:1] == before['citations']
    assert article['citations'][1]['location'] == PATH
    assert article['versions'][-1]['content'] == before['content']
    assert article['versions'][-1]['citations'] == before['citations']
    assert article['contentVersion'] == before['contentVersion'] + 1
    assert article['contentHash'] == content_hash(article) != before['contentHash']
    assert evidence_hash(article) == evidence_hash(before)
    assert article['verification'] is None and article['approval'] is None
    assert article['claims'] == before['claims']
    assert repair_citation_bindings(article) == 0


def test_repair_puts_marker_at_claim_sentence_not_at_end_of_paragraph():
    followup = ' Kiểm tra lại trước khi tưới.'
    article = prepare('C', followup=followup)
    assert repair_citation_bindings(article) == 1
    assert article['content'][0]['paragraphs'][0] == ANSWER + ' [2]' + followup
    assert article['faq'][0]['answer'] == article['content'][0]['paragraphs'][0]
    revised = begin(article)
    changed = [u['path'] for u in revised['units'] if u['id'] not in revised['classifications']]
    assert changed == [PATH + '.sentence.0', PATH + '.sentence.1']


@pytest.mark.parametrize(('tiers', 'added'), [(('C', 'C'), 0), (('B',), 0), (('B', 'B'), 2), (('A', 'B'), 1)])
def test_numerical_repair_requires_direct_tier_a_or_independent_b_pair(tiers, added):
    assert repair_citation_bindings(prepare(*tiers, numerical=True)) == added


@pytest.mark.parametrize('invalid', ['stale', 'partial', 'refutes', 'unchecked', 'false_check', 'wrong_quote', 'suspicious'])
def test_repair_never_uses_unconfirmed_evidence(invalid):
    article = prepare('C')
    report = article['verification']
    claim = report['claims'][0]
    row = claim['evidenceAssessment']['items'][0]
    if invalid == 'stale':
        article['title'] += '!'
    elif invalid == 'partial':
        report['complete'] = False
    elif invalid == 'refutes':
        row['relation'] = 'refutes'
    elif invalid == 'unchecked':
        claim['checked'] = False
    elif invalid == 'false_check':
        row['checks']['predicate'] = False
    elif invalid == 'wrong_quote':
        row['quote'] = 'Không khớp đoạn nguồn.'
    elif invalid == 'suspicious':
        article['evidenceSources'][1]['chunks'][0]['security']['suspicious'] = True
        report['evidenceHash'] = evidence_hash(article)
    article['claims'] = copy.deepcopy(report['claims'])
    before = copy.deepcopy(article)
    assert repair_citation_bindings(article) == 0
    assert article == before


def test_explicit_recheck_runs_at_most_one_citation_repair(monkeypatch):
    article = prepare('C', 'C')
    article.update(repairCitationBindings=True, revisionCount=1)
    old_claims = copy.deepcopy(article['claims'])

    class Stub:
        model = 'fixture'
        def for_model(self, model):
            return self

    def completed(target, *_):
        if not target['verification']['complete']:
            # Simulate a different valid source being discovered on the second check.
            fresh_claims = copy.deepcopy(old_claims)
            alternate = target['evidenceSources'][2]['chunks'][0]
            fresh_claims[0]['evidenceAssessment']['items'] = [{**fresh_claims[0]['evidenceAssessment']['items'][0],
                'sourceId': alternate['sourceId'], 'evidenceId': alternate['id'], 'quote': alternate['quote']}]
            target['verification'].update(phase='complete', complete=True, claims=fresh_claims)
            target['claims'] = copy.deepcopy(fresh_claims)
        return True

    monkeypatch.setattr(workflow, 'advance_verification', completed)
    state = {'sources': [], 'articles': []}
    workflow.advance(article, state, Stub())
    assert article['stageIndex'] == 1 and not article['verification']['complete']
    assert 'repairCitationBindings' not in article
    workflow.advance(article, state, Stub())
    assert article['stageIndex'] == 2
    assert article['content'][0]['paragraphs'] == [ANSWER + ' [2]']
    assert len(article['versions']) == 1
