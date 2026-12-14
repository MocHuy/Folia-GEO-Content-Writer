import copy
from uuid import uuid4

import pytest

from backend.api.errors import ApiError
from backend.domains.knowledge.claim_report_boundary import attach_claim_report, normalize_claim_report
from backend.agent.claim_extraction import extract_atomic_claims
from backend.agent.content import content_hash, evidence_hash, reasons, touch
from backend.tests.publishing.test_n5_publication import prepare, login, ok, approve_content, proposal
from backend.storage.workspace import Store


def raw_report(article):
    chunk = article['evidenceSources'][0]['chunks'][0]
    claims = [{**c, 'verdict':'supported', 'action':'keep',
               'checks':dict(subject=True,predicate=True,quantity=True,scope=True),
               'evidence':[{'chunkId':chunk['id'], 'sourceId':chunk['sourceId'],
                 'snapshotId':chunk['snapshotId'], 'domain':'www.fda.gov', 'trustTier':'A',
                 'quote':chunk['quote'],'startOffset':0,'endOffset':len(chunk['quote'])}],
               'explanation':'Fixture for boundary validation'} for c in extract_atomic_claims(article)]
    return {'id':str(uuid4()), 'articleId':article['id'],'contentVersion':article['contentVersion'],
            'contentHash':'sha256:'+content_hash(article),'evidenceHash':'sha256:'+evidence_hash(article),
            'policyVersion':'grounding-python-v2','checkedAt':'2026-11-11T00:00:00Z','round':1,
            'claims':claims,'summary':{'totalClaims':len(claims),'supported':len(claims),
              'contradicted':0,'unverifiable':0,'numericalClaims':len(claims),'passGate':True}}


def source_article():
    quote = 'Trà có khối lượng 100 g.'
    snapshot = 'sha256:'+'a'*64
    chunk = {'id':snapshot+':c1','sourceId':'source-a','snapshotId':snapshot,
             'quote':quote,'startOffset':0,'endOffset':len(quote), 'domain':'www.fda.gov',
             'trustTier':'A','security':{'suspicious':False}}
    article = {'id':'a1','title':'Trà mẫu','excerpt':'','keyword':'trà','intent':'informational',
        'engine':'ai','aiDisclosure':True,'status':'review','contentVersion':1,
        'content':[{'heading':'Pha trà','paragraphs':[quote]}],
        'evidenceSources':[{'id':'source-a','origin':'web','domain':'www.fda.gov','content':quote,'chunks':[chunk]}]}
    touch(article)
    return article


def test_n3_report_attaches_atomically_with_original_and_current_gate(tmp_path):
    store=Store(tmp_path/'workspace.sqlite3')
    article=source_article()
    store.state['articles']=[article]; store.save()
    report=raw_report(article)
    result=attach_claim_report(store,'a1',report)
    assert result['complete'] and reasons(article)==[]
    assert store.n5.records('verification','a1')[0]['sourceReport']==report
    restarted=Store(tmp_path/'workspace.sqlite3')
    assert reasons(restarted.state['articles'][0])==[]


@pytest.mark.parametrize('attack',['hash','summary','missing','quote','offset','policy','location','duplicate','checks'])
def test_n3_boundary_rejects_tampering_and_omissions(attack):
    article=source_article(); report=raw_report(article)
    if attack=='hash':report['contentHash']='sha256:'+'b'*64
    elif attack=='summary':report['summary']['supported']=0
    elif attack=='missing':report['claims']=[]
    elif attack=='quote':report['claims'][0]['evidence'][0]['quote']='Bịa nguồn'
    elif attack=='offset':report['claims'][0]['evidence'][0]['startOffset']=1
    elif attack=='policy':report['policyVersion']='grounding-python-v1'
    elif attack=='location':report['claims'][0]['location']['path']='content.99.paragraphs.0'
    elif attack=='duplicate':report['claims'].append(copy.deepcopy(report['claims'][0]))
    elif attack=='checks':report['claims'][0]['checks']['quantity']=False
    with pytest.raises(ApiError):normalize_claim_report(report,article)


def test_tier_c_cannot_be_promoted_by_claim_report():
    article=source_article();report=raw_report(article)
    article['evidenceSources'][0]['chunks'][0]['trustTier']='C'
    article['evidenceSources'][0]['chunks'][0]['domain']='example.test'
    article['evidenceSources'][0]['domain']='example.test'
    report['evidenceHash']='sha256:'+evidence_hash(article)
    with pytest.raises(ApiError,match='nguồn A'):normalize_claim_report(report,article)


def test_two_b_sources_must_be_independent():
    article=source_article()
    first=article['evidenceSources'][0]
    first['domain']='first.example.test';first['chunks'][0].update(trustTier='B',domain=first['domain'])
    other=copy.deepcopy(first)
    other.update(id='source-b',domain='second.example.test')
    other['chunks'][0].update(id='sha256:'+'b'*64+':c1',snapshotId='sha256:'+'b'*64,
                              sourceId='source-b',domain=other['domain'])
    article['evidenceSources'].append(other)
    report=raw_report(article)
    report['claims'][0]['evidence'][0]['trustTier']='B'
    report['claims'][0]['evidence'].append({**report['claims'][0]['evidence'][0],
        'chunkId':other['chunks'][0]['id'],'sourceId':'source-b','snapshotId':other['chunks'][0]['snapshotId'],
        'domain':other['domain']})
    assert normalize_claim_report(report,article)['complete']
    other['domain']=first['domain']
    report['evidenceHash']='sha256:'+evidence_hash(article)
    with pytest.raises(ApiError):normalize_claim_report(report,article)


def test_attachment_rejects_late_result_without_destroying_current_state(tmp_path):
    store=Store(tmp_path/'workspace.sqlite3');article=source_article()
    store.state['articles']=[article];store.save()
    report=raw_report(article)
    article['title']='Đã sửa nội dung';touch(article);store.save()
    before=copy.deepcopy(store.state)
    with pytest.raises(ApiError):attach_claim_report(store,'a1',report)
    assert store.state==before and store.n5.records('verification','a1')==[]


def test_native_checker_attachment_entry_point(tmp_path):
    from backend.agent.fact_checker import FactCheckerService
    store=Store(tmp_path/'workspace.sqlite3');article=source_article()
    store.state['articles']=[article];store.save()
    checker=FactCheckerService.__new__(FactCheckerService)
    checker.check_article=raw_report
    assert checker.check_and_attach(store,'a1')['complete']


def test_v1_verification_is_readable_but_does_not_pass_gate():
    article=source_article();report=normalize_claim_report(raw_report(article),article)
    article.update(verification=report,claims=report['claims'])
    report['policyVersion']='grounding-python-v1'
    assert any('Chính sách' in r for r in reasons(article))


def test_schema_requires_content_approval_and_preserves_it(tmp_path):
    app,client,remote,revision=prepare(tmp_path)
    article=app.state.store.state['articles'][0]
    article.pop('schemaResult',None)
    assert client.post('/api/articles/a1/schema',json={'revisionId':revision}).status_code==409
    approve_content(client,revision)
    login(client,'writer')
    schema=ok(client.post('/api/articles/a1/schema',json={'revisionId':revision}))
    assert schema['valid']
    assert ok(client.get('/api/articles/a1/submission'))['contentApproved']
    job=ok(proposal(client,revision))
    assert job['state']=='awaiting_approval' and remote.writes==0


def test_schema_and_old_editor_policy_do_not_open_gate_after_content_edit(tmp_path):
    app,client,remote,revision=prepare(tmp_path)
    approve_content(client,revision)
    article=app.state.store.state['articles'][0]
    article['title']+=' mới';touch(article);app.state.store.save()
    login(client,'writer')
    assert client.post('/api/articles/a1/schema',json={'revisionId':app.state.n5.current(article)}).status_code==409
    assert remote.writes==0
