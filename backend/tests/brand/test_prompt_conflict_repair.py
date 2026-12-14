"""Fixture-only regressions; no provider use or hidden acceptance labels."""
import copy
import json
from types import SimpleNamespace
import pytest
from backend.domains.brand.prompt_conflict_repair import rewrite_conflicts, dedup_with_conflict_repair
from backend.tools.demos.prompt_generation_demo import demo_brand
from backend.tests.brand.test_semantic_dedup import prompt_set


class Writer:
    def __init__(self): self.calls=[]
    def json(self,**kwargs):
        self.calls.append(kwargs)
        request=json.loads(kwargs['user'])
        if kwargs['name']=='prompt_quality_review':
            from backend.domains.brand.prompt_review import CRITERIA
            return dict(data=dict(judgments=[dict(id=r['id'],observed_intent=r['intent'],**{k:'pass' for k in CRITERIA}) for r in request['candidates']]))
        targets=request['targets']
        return dict(data=dict(replacements=[dict(id=r['id'],text=f"Khi mang túi trong điều kiện {len(self.calls)}, nên kiểm tra đường may và lớp lót thế nào?",keywords=['đường may','lớp lót']) for r in targets]))


def conflict(value):
    return dict(left_id=value['prompts'][0]['id'],right_id=value['prompts'][1]['id'],verdict='same_answer',reason='Fixture conflict')


def test_rewrite_changes_only_selected_question_content_and_preserves_bindings():
    value=prompt_set();before=copy.deepcopy(value);writer=Writer()
    revised,trace=rewrite_conflicts(value,demo_brand(),writer,[conflict(value)])
    assert value==before
    target=value['prompts'][1]['id'];assert trace['changed_ids']==[target]
    for old,new in zip(value['prompts'],revised['prompts']):
        if old['id']!=target: assert old==new
        else:
            assert old['text']!=new['text']
            assert all(old[k]==new[k] for k in ('id','topic','persona','intent'))
    assert 'expected_checks' not in writer.calls[0]['user']
    assert 'provenance' not in json.loads(writer.calls[0]['user'])['brand']
    assert 'claims' not in json.loads(writer.calls[0]['user'])['brand']


@pytest.mark.parametrize('eventual_pass',[True,False])
def test_rewrite_never_creates_approval_and_always_rechecks_with_dedup(eventual_pass):
    value=prompt_set();writer=Writer();seen=[]
    def dedup(current,brand,embedding,**kwargs):
        assert 'pair_decisions' not in kwargs and 'pair_cache_seed' not in kwargs
        seen.append(copy.deepcopy(current))
        passed=eventual_pass and len(seen)==2
        return dict(status='passed' if passed else 'needs_review',prompt_set=current if passed else None,
            candidate_prompts=current['prompts'],report={'final_pairs':{'semantic_decisions':[conflict(current)]}})
    result,history=dedup_with_conflict_repair(value,demo_brand(),SimpleNamespace(model='fixture'),writer,deduplicator=dedup)
    assert len(seen)==(2 if eventual_pass else 3)
    assert result['status']==('passed' if eventual_pass else 'needs_review')
    assert seen[0]['prompts'][1]['text']!=seen[1]['prompts'][1]['text']
    assert history[0]['result']['status']=='needs_review'
    assert history[0]['result']['candidate_prompts'][1]['text']==value['prompts'][1]['text']


def test_unchanged_or_duplicate_replacement_is_rejected():
    value=prompt_set()
    class Unchanged:
        def json(self,**kwargs):
            r=json.loads(kwargs['user'])['targets'][0]
            return dict(data=dict(replacements=[{k:r[k] for k in ('id','text','keywords')}]))
    with pytest.raises(ValueError,match='unchanged_conflict_question'):
        rewrite_conflicts(value,demo_brand(),Unchanged(),[conflict(value)])



def test_rejected_rewrite_cannot_reach_embedding_or_be_reported_as_passed():
    class BadWriter(Writer):
        def json(self,**kwargs):
            result=super().json(**kwargs)
            if kwargs['name']=='prompt_quality_review':
                result['data']['judgments'][0]['useful_on_topic']='fail'
            return result
    value=prompt_set();seen=[]
    def dedup(current,*args,**kwargs):
        seen.append(current)
        return dict(status='needs_review',prompt_set=None,candidate_prompts=current['prompts'],report={'final_pairs':{'semantic_decisions':[conflict(current)]}})
    result,history=dedup_with_conflict_repair(value,demo_brand(),SimpleNamespace(model='fixture'),BadWriter(),deduplicator=dedup)
    assert len(seen)==1 and result['status']=='needs_review'
    assert history[0]['quality_review']['status']=='rejected'


def two_competitor_brand():
    """Demo brand plus a second fictional competitor, declared in the brief with provenance."""
    brand=demo_brand()
    text=brand['sources'][0]['text'].replace('Đối thủ: Lá Xanh.','Đối thủ: Lá Xanh, Đồi Mây.')
    brand['sources'][0]['text']=text
    brand['attributes']['competitors'].append(dict(id='competitor-2',name='Đồi Mây',aliases=[]))
    brand['provenance'].append(dict(path='/attributes/competitors/1/name',source_id='brief-1',quote='Đồi Mây',
        start=text.index('Đồi Mây'),end=text.index('Đồi Mây')+len('Đồi Mây')))
    return brand


def nav_conflict(value):
    # UC01 full-brief run 5: two navigational rows asked for the same page of one competitor.
    rows=value['prompts']
    return dict(left_id=rows[15]['id'],right_id=rows[17]['id'],verdict='same_answer',reason='Cùng trang của Lá Xanh')


class NavWriter:
    def __init__(self,text): self.text,self.calls=text,[]
    def json(self,**kwargs):
        self.calls.append(kwargs)
        targets=json.loads(kwargs['user'])['targets']
        return dict(data=dict(replacements=[dict(id=r['id'],text=self.text,keywords=['trang']) for r in targets]))


def test_navigational_conflict_suggests_least_used_other_owner():
    value=prompt_set();brand=two_competitor_brand()
    writer=NavWriter('Trang hướng dẫn chọn ấm pha trà của Đồi Mây nằm ở đâu?')
    revised,trace=rewrite_conflicts(value,brand,writer,[nav_conflict(value)])
    request=json.loads(writer.calls[0]['user'])
    guidance=request['targets'][0]['navigational_guidance']
    # Mộc Trà already uses 3/30 mentions, so only the unused competitor is offered.
    assert guidance['conflicting_owners']==['Lá Xanh']
    assert guidance['suggested_owners']==['Đồi Mây']
    assert guidance['navigational_owner_usage']=={'Lá Xanh':2,'Đồi Mây':0}
    assert 'suggested_owners' in writer.calls[0]['system']
    assert 'navigational_same_owner' not in trace
    assert revised['prompts'][17]['text'].endswith('Đồi Mây nằm ở đâu?')


def test_navigational_rewrite_keeping_owner_is_traced_not_hidden():
    value=prompt_set();brand=two_competitor_brand()
    writer=NavWriter('Trang chính sách giao hàng của Lá Xanh nằm ở đâu?')
    _,trace=rewrite_conflicts(value,brand,writer,[nav_conflict(value)])
    assert trace['navigational_same_owner']==[value['prompts'][17]['id']]


def test_non_navigational_target_gets_no_owner_guidance():
    value=prompt_set();writer=Writer()
    rewrite_conflicts(value,demo_brand(),writer,[conflict(value)])
    assert 'navigational_guidance' not in json.loads(writer.calls[0]['user'])['targets'][0]


def test_rewrite_with_compound_question_is_rejected():
    # Run 5 round 2: "... ở menu chính nào, và người dùng thường chuyển đến mục đó từ khu vực nào?"
    value=prompt_set()
    writer=NavWriter('Mục chọn ấm của Lá Xanh nằm ở menu chính nào, và người dùng thường chuyển đến mục đó từ khu vực nào?')
    with pytest.raises(ValueError,match='conflict_replacement_form'):
        rewrite_conflicts(value,demo_brand(),writer,[nav_conflict(value)])


def test_guarded_and_threshold_pairs_send_actionable_reasons():
    # UC01 B2 run 1: with the guard text as reason the writer returned all targets unchanged.
    value=prompt_set();rows=value['prompts'];writer=Writer()
    guarded=dict(left_id=rows[0]['id'],right_id=rows[1]['id'],verdict='uncertain',similarity=0.83,model_verdict='same_answer',
        guard='different_intents',reason='Hai câu có ý định khác nhau; cần rà mục tiêu trả lời trước khi loại.')
    near=dict(left_id=rows[2]['id'],right_id=rows[3]['id'],verdict='same_answer',similarity=0.85,reason='near_cosine_threshold')
    try: rewrite_conflicts(value,demo_brand(),writer,[guarded,near])
    except ValueError: pass  # fixture writer repeats text; only the request matters here
    request=json.loads(writer.calls[0]['user'])
    reasons=[c['reason'] for c in request['conflicts']]
    assert 'cần cùng một câu trả lời' in reasons[0] and '0.83' in reasons[0]
    assert 'cùng câu trả lời' in reasons[1] and 'near_cosine_threshold' not in reasons[1]
    assert 'trả lại câu cũ là lỗi' in writer.calls[0]['system']


class SequenceWriter(Writer):
    """Returns the given rewrite texts in order; quality review always passes."""
    def __init__(self,texts): super().__init__();self.texts=list(texts);self.rewrites=[]
    def json(self,**kwargs):
        if kwargs['name']=='prompt_quality_review': return super().json(**kwargs)
        self.calls.append(kwargs);request=json.loads(kwargs['user']);self.rewrites.append(request)
        text=self.texts[min(len(self.rewrites),len(self.texts))-1]
        return dict(data=dict(replacements=[dict(id=r['id'],text=text,keywords=['ấm']) for r in request['targets']]))


def commercial_conflict(value):
    rows=value['prompts']
    return dict(left_id=rows[19]['id'],right_id=rows[23]['id'],verdict='same_answer',similarity=0.85,reason='near_cosine_threshold')


def recording_dedup(seen,passes_on):
    def dedup(current,*args,**kwargs):
        seen.append(copy.deepcopy(current));passed=len(seen)==passes_on
        return dict(status='passed' if passed else 'needs_review',prompt_set=current if passed else None,
            candidate_prompts=current['prompts'],report={'final_pairs':{'semantic_decisions':[commercial_conflict(current)]}})
    return dedup


def test_rewrite_losing_purchase_signal_is_retried_with_the_fix():
    # B2 run 2, narrow-industry: "... đáng mua hơn ...?" became "... bền hơn ...?" and the loop
    # stopped with one repair left. The next try now gets the rejected text and the B03 fix.
    value=prompt_set();seen=[]
    writer=SequenceWriter(['Ấm gốm hay ấm sứ bền hơn khi pha trà mỗi ngày?',
                           'Với ngân sách dưới 300 nghìn, nên mua ấm gốm hay ấm sứ?'])
    result,history=dedup_with_conflict_repair(value,demo_brand(),SimpleNamespace(model='fixture'),writer,
        deduplicator=recording_dedup(seen,2))
    assert result['status']=='passed' and len(writer.rewrites)==2 and len(seen)==2
    assert 'rejected_rewrites' not in writer.rewrites[0]
    rejected=writer.rewrites[1]['rejected_rewrites']
    assert rejected[0]['text']=='Ấm gốm hay ấm sứ bền hơn khi pha trà mỗi ngày?'
    assert rejected[0]['codes']==['commercial_without_purchase_signal']
    assert 'Cân nhắc mua' in rejected[0]['problems'][0]
    assert history[0]['rejected_rewrites'][0]['error_code']=='conflict_replacement_form'
    assert 'rewrite_error' not in history[0]
    assert seen[1]['prompts'][23]['text']=='Với ngân sách dưới 300 nghìn, nên mua ấm gốm hay ấm sứ?'


def test_unchanged_rewrite_is_retried_with_feedback():
    value=prompt_set();seen=[];old=value['prompts'][23]['text']
    writer=SequenceWriter([old,'Với ngân sách dưới 300 nghìn, nên mua ấm gốm hay ấm sứ?'])
    result,_=dedup_with_conflict_repair(value,demo_brand(),SimpleNamespace(model='fixture'),writer,
        deduplicator=recording_dedup(seen,2))
    assert result['status']=='passed'
    assert writer.rewrites[1]['rejected_rewrites'][0]['text']==old


def test_rejected_rewrites_stop_after_three_retries():
    value=prompt_set();seen=[]
    writer=SequenceWriter(['Ấm gốm hay ấm sứ bền hơn khi pha trà mỗi ngày?'])
    result,history=dedup_with_conflict_repair(value,demo_brand(),SimpleNamespace(model='fixture'),writer,
        deduplicator=recording_dedup(seen,99))
    assert len(writer.rewrites)==4 and len(seen)==1
    assert result['status']=='needs_review'
    # Every rejected text is sent back, not only the last one.
    assert len(writer.rewrites[3]['rejected_rewrites'])==3
    assert history[0]['rewrite_error']=='conflict_replacement_form'
    assert len(history[0]['rejected_rewrites'])==4


def test_rewrite_of_a_set_short_after_cosine_drop_is_accepted():
    # B2 run 3, injection: B04 dropped one question and stopped at a pair before refilling;
    # the 29-question set must not make every rewrite fail on too_few_prompts.
    value=prompt_set();value['prompts']=[r for r in value['prompts'] if r['id']!='p23']
    writer=SequenceWriter(['Với ngân sách dưới 300 nghìn, nên mua ấm gốm hay ấm sứ?'])
    pair=dict(left_id='p20',right_id='p24',verdict='same_answer',similarity=0.84,reason='Cùng chọn mua')
    revised,trace=rewrite_conflicts(value,demo_brand(),writer,[pair])
    assert trace['changed_ids']==['p24'] and len(revised['prompts'])==29


def test_rewrite_introducing_a_set_problem_is_still_rejected():
    value=prompt_set();value['prompts']=[r for r in value['prompts'] if r['id']!='p23']
    duplicate=value['prompts'][19]['text']
    writer=SequenceWriter([duplicate])
    pair=dict(left_id='p20',right_id='p24',verdict='same_answer',similarity=0.84,reason='Cùng chọn mua')
    with pytest.raises(ValueError,match='invalid_conflict_replacements') as caught:
        rewrite_conflicts(value,demo_brand(),writer,[pair])
    assert 'too_few_prompts' not in caught.value.issues and caught.value.issues


def test_rewrite_target_lists_closest_retained_questions_of_its_topic():
    # UC01 B2 run 4, injection: rewriting p09 away from p04 landed on p02 and made new pairs.
    value=prompt_set();rows=value['prompts'];writer=Writer()
    target=rows[1];left=rows[0]
    near=next(r for r in rows[2:] if r['topic']==target['topic'])
    near['text']=target['text'].rstrip('?')+' cho người mới?'
    other_topic=rows[5]
    other_topic.update(topic='Chủ đề khác',text=target['text'])
    rewrite_conflicts(value,demo_brand(),writer,[conflict(value)])
    listed=json.loads(writer.calls[0]['user'])['targets'][0]['similar_retained']
    ids=[row['id'] for row in listed]
    assert ids[0]==near['id'] and len(ids)<=5
    assert left['id'] not in ids and target['id'] not in ids and other_topic['id'] not in ids
    assert 'similar_retained' in writer.calls[0]['system']


def test_similar_retained_is_not_stored_in_the_revised_set():
    value=prompt_set();writer=Writer()
    revised,_=rewrite_conflicts(value,demo_brand(),writer,[conflict(value)])
    assert all('similar_retained' not in row for row in revised['prompts'])


def waiting(rows, decisions, review_status='reviewed'):
    """A B04 result stopped at pair review, shaped like deduplicate_prompt_set's."""
    return dict(status='needs_review', prompt_set=None, candidate_prompts=copy.deepcopy(rows),
                report=dict(issues=[dict(code='semantic_pairs_need_review', path='/prompts')],
                            pair_reviews=[dict(status=review_status)],
                            final_pairs=dict(semantic_decisions=decisions)))


def pair(rows, left, right, verdict='same_answer', similarity=0.84):
    return dict(left_id=rows[left]['id'], right_id=rows[right]['id'], verdict=verdict,
                similarity=similarity, reason=f'Fixture {verdict}')


def test_same_answer_pair_left_after_rewrites_drops_the_later_question_and_refills():
    # UC01 runs r6 to r8 (07/12/2026): B04 stopped at same_answer pairs below cosine 0.9.
    value = prompt_set(); rows = value['prompts']; calls = []
    def dedup(current, brand, embedding, **kwargs):
        calls.append(dict(current=copy.deepcopy(current), kwargs=copy.deepcopy(kwargs)))
        if len(calls) == 1:
            # p0/p1 same answer; p2/p3 judged different and stays cached.
            return waiting(current['prompts'], [pair(rows, 1, 0), pair(rows, 2, 3, 'different_answers')])
        return dict(status='passed', prompt_set=current, candidate_prompts=current['prompts'],
                    report=dict(issues=[], final_pairs=dict(semantic_decisions=[])))
    result, history = dedup_with_conflict_repair(value, demo_brand(), SimpleNamespace(model='fixture'), Writer(),
                                                 deduplicator=dedup, max_repairs=0)
    assert result['status'] == 'passed' and len(calls) == 2
    later, earlier = rows[1]['id'], rows[0]['id']
    second = calls[1]
    assert [r['id'] for r in second['current']['prompts']] == [r['id'] for r in rows if r['id'] != later]
    assert [r['id'] for r in second['kwargs']['excluded_prompts']] == [later]
    assert second['kwargs']['max_refills'] == 3
    seeded = {(s['left_id'], s['right_id']) for s in second['kwargs']['pair_cache_seed']}
    assert seeded == {(rows[2]['id'], rows[3]['id']), (rows[3]['id'], rows[2]['id'])}
    dropped = history[-1]['auto_dropped']
    assert [(d['id'], d['kept_id']) for d in dropped] == [(later, earlier)]
    assert dropped[0]['text'] == rows[1]['text'] and dropped[0]['reviewer_reason'] == 'Fixture same_answer'
    assert value['prompts'] == rows  # input untouched


@pytest.mark.parametrize('decisions,review_status', [
    (lambda rows: [pair(rows, 0, 1), pair(rows, 2, 3, 'uncertain')], 'reviewed'),
    (lambda rows: [pair(rows, 0, 1)], 'failed'),
])
def test_uncertain_pairs_or_an_incomplete_review_still_wait_for_a_person(decisions, review_status):
    value = prompt_set(); calls = []
    def dedup(current, *args, **kwargs):
        calls.append(current)
        return waiting(current['prompts'], decisions(current['prompts']), review_status)
    result, history = dedup_with_conflict_repair(value, demo_brand(), SimpleNamespace(model='fixture'), Writer(),
                                                 deduplicator=dedup, max_repairs=0)
    assert len(calls) == 1 and result['status'] == 'needs_review'
    assert not any('auto_dropped' in step for step in history)


def test_auto_drop_rounds_are_bounded_and_excluded_questions_accumulate():
    value = prompt_set(); calls = []
    def dedup(current, *args, **kwargs):
        calls.append(copy.deepcopy(kwargs))
        return waiting(current['prompts'], [pair(current['prompts'], 0, 1)])
    result, history = dedup_with_conflict_repair(value, demo_brand(), SimpleNamespace(model='fixture'), Writer(),
                                                 deduplicator=dedup, max_repairs=0)
    assert len(calls) == 3 and result['status'] == 'needs_review'
    assert len(calls[2]['excluded_prompts']) == 2
    assert sum(len(step.get('auto_dropped', [])) for step in history) == 2
    with pytest.raises(ValueError, match='invalid_auto_drop_limit'):
        dedup_with_conflict_repair(value, demo_brand(), SimpleNamespace(model='fixture'), Writer(),
                                   deduplicator=dedup, max_drops=3)


def test_same_answer_chain_drops_one_question_per_overlapping_pair():
    from backend.domains.brand.prompt_conflict_repair import same_answer_drops
    rows = prompt_set()['prompts']
    # A~B and B~C: dropping B (later than A) already separates C.
    drops = same_answer_drops(rows, [pair(rows, 1, 2, similarity=0.82), pair(rows, 0, 1, similarity=0.86)])
    assert [(d['id'], d['kept_id']) for d in drops] == [(rows[1]['id'], rows[0]['id'])]
    # Order inside a pair does not matter: the earlier row is always kept.
    drops = same_answer_drops(rows, [pair(rows, 5, 3)])
    assert [(d['id'], d['kept_id']) for d in drops] == [(rows[5]['id'], rows[3]['id'])]


def test_every_dedup_pass_asks_for_spare_refill_candidates():
    # Runs 12/12/2026 echo: without spares one rejected candidate cost a whole refill round.
    seen = []

    def dedup(value, brand, embeddings, **kwargs):
        seen.append(kwargs['refill_reserve'])
        return dict(status='passed', prompt_set=value, candidate_prompts=value['prompts'], report={})

    dedup_with_conflict_repair(prompt_set(), demo_brand(), SimpleNamespace(model='fixture'), None, deduplicator=dedup)
    assert seen == [2]


def test_rewrite_refused_by_the_quality_review_is_retried_with_its_reason():
    # Run 12/12/2026 plan-r1 food: one refused rewrite ended the repair with a rewrite still left.
    class Once(SequenceWriter):
        reviews=0
        def json(self,**kwargs):
            result=super().json(**kwargs)
            if kwargs['name']=='prompt_quality_review':
                self.reviews+=1
                if self.reviews==1:
                    result['data']['judgments'][0].update(natural_clear='fail',reason='Câu gượng.')
            return result
    value=prompt_set();seen=[]
    writer=Once(['Nên mua ấm gốm hay ấm sứ cho bếp nhỏ của mình?','Với ngân sách dưới 300 nghìn, nên mua ấm gốm hay ấm sứ?'])
    result,history=dedup_with_conflict_repair(value,demo_brand(),SimpleNamespace(model='fixture'),writer,
        deduplicator=recording_dedup(seen,2))
    assert result['status']=='passed' and 'rewrite_error' not in history[0]
    assert writer.rewrites[1]['rejected_rewrites'][0]['problems']==['Câu gượng.']
