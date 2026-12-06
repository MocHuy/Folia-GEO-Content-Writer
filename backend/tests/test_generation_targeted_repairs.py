"""Offline fixture tests for metadata and brand-term collision repairs."""
import copy
import json
import pytest
from backend.domains.brand.prompt_generation import generate_prompts, PromptGenerationError
from backend.domains.brand.prompt_review import CRITERIA
from backend.prompt_generation_demo import demo_brand, TOPICS
from backend.tests.test_semantic_dedup import prompt_set
from backend.tests.test_prompt_diversity import IntentStub
from backend.provider import ProviderError


def setup_case():
    value=prompt_set()
    slots=[dict(topic=r['topic'],persona=r['persona'],aspect=f"Aspect {i} của Lá Xanh",answer_goal=f"Goal {i}",intent=r['intent']) for i,r in enumerate(value['prompts'])]
    groups={intent:[{k:r[k] for k in ('topic','persona','aspect','answer_goal')} for r in slots if r['intent']==intent] for intent in ('informational','navigational','commercial','transactional')}
    labels={r['answer_goal']:r['intent'] for r in slots};labels.update({r['text']:r['intent'] for r in value['prompts']})
    return value,groups,labels


def test_persona_mismatch_is_rewritten_with_plan_binding_and_other_rows_preserved():
    value,_,labels=setup_case()
    # Two personas alternate so each intent group stays balanced (planning_persona_unbalanced).
    for index,row in enumerate(value['prompts']):row['persona']='student' if index%2 else 'home'
    groups={intent:[dict(topic=r['topic'],persona=r['persona'],aspect=f"Aspect {i} của Lá Xanh",answer_goal=f"Goal {i}")
                    for i,r in enumerate(value['prompts']) if r['intent']==intent] for intent in ('informational','navigational','commercial','transactional')}
    candidate={k:value[k] for k in ('brand_profile','topics','prompts')};bad=copy.deepcopy(candidate)
    right=bad['prompts'][11]['persona'];bad['prompts'][11]['persona']='student' if right!='student' else 'home'
    replacement=dict(text='Làm thế nào ghi lại các ý quan trọng trong khi học?',keywords=['ghi chú'])
    labels[replacement['text']]=value['prompts'][11]['intent']
    client=IntentStub(dict(groups=groups),bad,dict(replacements=[replacement]),labels=labels)
    brand=demo_brand();brand['attributes']['personas'].append(dict(id='student',name='Sinh viên',need='Ghi chú'))
    brand['sources'][0]['text']+=' Sinh viên. Ghi chú.'
    for key,text in [('name','Sinh viên'),('need','Ghi chú')]:
        start=brand['sources'][0]['text'].index(text)
        brand['provenance'].append(dict(path=f'/attributes/personas/1/{key}',source_id='brief-1',quote=text,start=start,end=start+len(text)))
    result=generate_prompts(brand,TOPICS,client,plan_with_model=True)
    payload=json.loads(client.calls[2]['user'])
    assert payload['repair_positions']==[12] and payload['repair_targets'][0]['persona']==right
    assert result['prompt_set']['prompts'][11]['persona']==right
    assert result['prompt_set']['prompts'][11]['text']==replacement['text']
    assert bad['prompts'][11]['persona']!=right
    assert result['prompt_set']['prompts'][:11]==value['prompts'][:11]


def test_timeout_retry_does_not_consume_the_two_content_repairs_for_brand_collision():
    value,groups,labels=setup_case();brand=demo_brand();brand['attributes']['name']='Nút Gốm';brand['attributes']['aliases']=[]
    # The fixture's navigational rows name "Mộc Trà"; after the rename it is a listed competitor.
    brand['attributes']['competitors'].append(dict(id='competitor-2',name='Mộc Trà',aliases=[]))
    brand['provenance'].append(dict(path='/attributes/competitors/1/name',source_id='brief-1',quote='Mộc Trà',start=0,end=7))
    candidate={k:value[k] for k in ('brand_profile','topics','prompts')};candidate=copy.deepcopy(candidate)
    candidate['prompts'][0].update(text='Làm sao bảo quản nút gốm khi giặt áo?',keywords=['nút gốm'])
    bad=dict(replacements=[dict(text='Nút gốm nên được cất như thế nào?',keywords=['nút gốm'])])
    good=dict(replacements=[dict(text='Chi tiết cài áo bằng gốm nên được cất như thế nào?',keywords=['cài áo'])])
    labels[good['replacements'][0]['text']]=candidate['prompts'][0]['intent']
    class Timed(IntentStub):
        timeout=False
        def json(self,**kwargs):
            if kwargs['name']=='brand_prompt_plan' and not self.timeout:
                self.timeout=True;raise ProviderError('timeout_read','fixture')
            return super().json(**kwargs)
    client=Timed(dict(groups=groups),candidate,bad,good,labels=labels)
    result=generate_prompts(brand,TOPICS,client,plan_with_model=True)
    assert result['planning']['repairs']==0 and result['planning']['transport_retries']==1
    assert result['repairs']==2 and result['report']['passed']
    for call in client.calls[2:]:
        payload=json.loads(call['user'])
        assert payload['brand_terms_to_avoid']==['Nút Gốm']
        assert payload['repair_feedback'][0]['failed_checks']


def test_quality_review_repairs_unnatural_question_and_preserves_failed_candidate_if_not_repaired():
    value,groups,labels=setup_case();candidate={k:value[k] for k in ('brand_profile','topics','prompts')};candidate=copy.deepcopy(candidate)
    candidate['prompts'][0]['text']='Ghi thế nào cho dễ phết lại?';labels[candidate['prompts'][0]['text']]='informational'
    replacement=dict(text='Làm sao ghi chú để dễ đọc lại sau buổi học?',keywords=['ghi chú'])
    labels[replacement['text']]='informational'
    class Quality(IntentStub):
        def json(self,**kwargs):
            if kwargs['name']=='prompt_quality_review':
                rows=json.loads(kwargs['user'])['candidates']
                judgments=[dict(id=r['id'],observed_intent=r['intent'],**{k:'pass' for k in CRITERIA}) for r in rows]
                for row,j in zip(rows,judgments):
                    if 'phết' in row['text']:j['natural_clear']='fail'
                return dict(data=dict(judgments=judgments))
            return super().json(**kwargs)
    client=Quality(dict(groups=groups),candidate,dict(replacements=[replacement]),labels=labels)
    result=generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True)
    assert result['quality_review']['status']=='accepted' and result['repairs']==1
    assert json.loads(client.calls[2]['user'])['repair_feedback'][0]['quality_checks']['natural_clear']=='fail'
    with pytest.raises(PromptGenerationError) as failure:
        generate_prompts(demo_brand(),TOPICS,Quality(dict(groups=groups),candidate,labels=labels),plan_with_model=True,review_quality=True,max_repairs=0)
    output=failure.value.as_dict()
    assert output['candidate_prompt_set']['prompts'][0]['text']==candidate['prompts'][0]['text']
    assert not output['report']['passed']


def test_quality_review_does_not_rejudge_accepted_unchanged_rows():
    # UC01 full (05/12/2026): the second quality pass re-judged all 30 rows and marked a row it
    # had accepted before as uncertain, after the last repair, so the set could never pass.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    candidate['prompts'][0]['text']='Ghi thế nào cho dễ phết lại?';labels[candidate['prompts'][0]['text']]='informational'
    replacement=dict(text='Làm sao ghi chú để dễ đọc lại sau buổi học?',keywords=['ghi chú'])
    labels[replacement['text']]='informational'
    seen=[]
    class Flaky(IntentStub):
        def json(self,**kwargs):
            if kwargs['name']=='prompt_quality_review':
                request=json.loads(kwargs['user']);rows=request['candidates'];seen.append(request)
                judgments=[dict(id=r['id'],observed_intent=r['intent'],**{k:'pass' for k in CRITERIA}) for r in rows]
                for row,j in zip(rows,judgments):
                    if 'phết' in row['text']:j['natural_clear']='fail'
                    if len(seen)>1 and row['id']=='p9':j['grounded_presuppositions']='uncertain'  # Flip if re-judged.
                return dict(data=dict(judgments=judgments))
            return super().json(**kwargs)
    result=generate_prompts(demo_brand(),TOPICS,Flaky(dict(groups=groups),candidate,dict(replacements=[replacement]),labels=labels),
                            plan_with_model=True,review_quality=True)
    assert result['report']['passed'] and result['repairs']==1
    assert [r['text'] for r in seen[1]['candidates']]==[replacement['text']]
    assert len(seen[1]['retained_prompts'])==29 and len(result['quality_review']['judgments'])==30
    assert result['quality_review']['accepted_ids']==[r['id'] for r in result['prompt_set']['prompts']]


def topic_reviewer(fail_ids, criterion='useful_on_topic'):
    class Reviewer(IntentStub):
        def json(self,**kwargs):
            if kwargs['name']=='prompt_quality_review':
                rows=json.loads(kwargs['user'])['candidates']
                judgments=[dict(id=r['id'],observed_intent=r['intent'],**{k:'pass' for k in CRITERIA}) for r in rows]
                for j in judgments:
                    if j['id'] in fail_ids: j[criterion]='fail'
                return dict(data=dict(judgments=judgments))
            return super().json(**kwargs)
    return Reviewer


def test_third_party_navigational_topic_fail_is_waived_and_recorded():
    # About Coffee web test (05/12/2026): every quality failure on third-party navigational
    # questions was useful_on_topic; the repair then removed the target.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    client=topic_reviewer({'p16'})(dict(groups=groups),candidate,labels=labels)
    result=generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True)
    assert result['report']['passed'] and result['repairs']==0
    assert result['quality_review']['waived_ids']==['p16']


@pytest.mark.parametrize('fail_id,criterion', [('p13','useful_on_topic'), ('p16','natural_clear')])
def test_waiver_never_covers_brand_rows_or_other_criteria(fail_id,criterion):
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    client=topic_reviewer({fail_id},criterion)(dict(groups=groups),candidate,labels=labels)
    with pytest.raises(PromptGenerationError) as failure:
        generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True,max_repairs=0)
    assert any(i['code']=='prompt_quality_mismatch' for i in failure.value.issues)


def test_form_and_intent_issues_are_repaired_in_the_same_attempt():
    # About Coffee web test (05/12/2026): intent was reviewed only after form issues were gone,
    # so both repairs went to one form issue and an intent mismatch surfaced with none left.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    candidate['prompts'][5]['text']='Ủ trà xanh ở nhiệt độ nào để tôi pha cho ngon?'
    labels[candidate['prompts'][5]['text']]=candidate['prompts'][5]['intent']
    labels[candidate['prompts'][19]['text']]='informational'  # Commercial slot judged informational.
    fixed=[dict(text='Ủ trà xanh ở nhiệt độ nào thì không bị đắng?',keywords=['trà']),
           dict(text='Nên mua trà xanh hay trà ô long nếu muốn tiết kiệm ngân sách?',keywords=['trà'])]
    labels[fixed[0]['text']]=candidate['prompts'][5]['intent'];labels[fixed[1]['text']]='commercial'
    client=topic_reviewer(set())(dict(groups=groups),candidate,dict(replacements=fixed),labels=labels)
    result=generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True,max_repairs=1)
    assert result['report']['passed'] and result['repairs']==1
    repair=json.loads(next(c['user'] for c in client.calls if c['name']=='brand_prompt_replacements'))
    assert repair['repair_positions']==[6,20]


def test_quality_reason_reaches_repair_and_long_reason_is_trimmed():
    # Web trials 05/12/2026: rejected rows were rewritten from pass/fail flags only and the last
    # repair often failed again. The reviewer's reason now reaches the writer.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    candidate['prompts'][0]['text']='Ghi thế nào cho dễ phết lại?';labels[candidate['prompts'][0]['text']]='informational'
    replacement=dict(text='Làm sao ghi chú để dễ đọc lại sau buổi học?',keywords=['ghi chú'])
    labels[replacement['text']]='informational'
    reason='Từ "phết lại" không có nghĩa trong ngữ cảnh ghi chép; nên dùng "đọc lại". '*8
    class Reviewer(IntentStub):
        def json(self,**kwargs):
            if kwargs['name']=='prompt_quality_review':
                assert 'reason' in kwargs['schema']['properties']['judgments']['items']['required']
                rows=json.loads(kwargs['user'])['candidates']
                judgments=[dict(id=r['id'],observed_intent=r['intent'],**{k:'pass' for k in CRITERIA}) for r in rows]
                for j,row in zip(judgments,rows):  # Rows without a reason mimic recorded reviews.
                    if 'phết' in row['text']: j.update(natural_clear='fail',reason=reason)
                return dict(data=dict(judgments=judgments))
            return super().json(**kwargs)
    client=Reviewer(dict(groups=groups),candidate,dict(replacements=[replacement]),labels=labels)
    result=generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True)
    assert result['report']['passed'] and result['repairs']==1
    repair=json.loads(next(c for c in client.calls if c['name']=='brand_prompt_replacements')['user'])
    checks=repair['repair_feedback'][0]['quality_checks']
    assert checks['natural_clear']=='fail' and checks['reason']==reason[:300] and checks['reason_truncated']
    assert all(j['reason']=='' for j in result['quality_review']['judgments'])


def seller_reviewer(fail_ids, observed='transactional'):
    class Reviewer(IntentStub):
        def json(self,**kwargs):
            if kwargs['name']=='prompt_quality_review':
                rows=json.loads(kwargs['user'])['candidates']
                judgments=[dict(id=r['id'],observed_intent=r['intent'],reason='',**{k:'pass' for k in CRITERIA}) for r in rows]
                for j in judgments:
                    if j['id'] in fail_ids:
                        j.update(intent='fail',grounded_presuppositions='fail',observed_intent=observed,
                                 reason='Không nêu người bán hay đơn hàng cụ thể.')
                return dict(data=dict(judgments=judgments))
            return super().json(**kwargs)
    return Reviewer


def test_unnamed_seller_transaction_fail_is_waived_and_recorded():
    # About Coffee web trials (06/12/2026): the reviewer failed every transactional question for
    # naming no seller, against its own policy, while observing transactional.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    ids={'p25','p26','p27','p28','p29','p30'}
    result=generate_prompts(demo_brand(),TOPICS,seller_reviewer(ids)(dict(groups=groups),candidate,labels=labels),
                            plan_with_model=True,review_quality=True)
    assert result['report']['passed'] and result['repairs']==0
    assert set(result['quality_review']['waived_ids'])==ids


@pytest.mark.parametrize('case', ['figure', 'observed_other', 'wording'])
def test_transaction_waiver_needs_observed_intent_no_figures_and_only_those_criteria(case):
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    reviewer=seller_reviewer({'p26'},observed='informational' if case=='observed_other' else 'transactional')
    if case=='figure':
        candidate['prompts'][25]['text']='Làm sao đặt mua 2 chiếc cân dùng để pha trà tại nhà?'
        labels[candidate['prompts'][25]['text']]='transactional'
    client=reviewer(dict(groups=groups),candidate,labels=labels)
    if case=='wording':
        original=client.json
        def json_with_wording(**kwargs):
            response=original(**kwargs)
            if kwargs['name']=='prompt_quality_review':
                for j in response['data']['judgments']:
                    if j['id']=='p26': j['natural_clear']='fail'
            return response
        client.json=json_with_wording
    with pytest.raises(PromptGenerationError) as failure:
        generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True,max_repairs=0)
    assert any(i['code']=='prompt_quality_mismatch' for i in failure.value.issues)


def test_duplicate_text_is_repaired_in_place():
    # About Coffee web trial (06/12/2026): one duplicated row triggered full regenerations that
    # brought new form issues on every attempt.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    candidate['prompts'][3]['text']=candidate['prompts'][2]['text']
    replacement=dict(text='Nên rửa ấm trà bằng nước nóng hay nước thường sau khi pha?',keywords=['rửa ấm'])
    labels[replacement['text']]=candidate['prompts'][3]['intent']
    client=IntentStub(dict(groups=groups),candidate,dict(replacements=[replacement]),labels=labels)
    result=generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True)
    repair=json.loads(client.calls[2]['user'])
    assert client.calls[2]['name']=='brand_prompt_replacements' and repair['repair_positions']==[4]
    assert result['report']['passed'] and result['prompt_set']['prompts'][3]['text']==replacement['text']
    assert result['prompt_set']['prompts'][:3]==candidate['prompts'][:3]


@pytest.mark.parametrize('extra,waived', [((), True), (('natural_clear',), False)])
def test_third_party_waiver_covers_intent_and_grounding_but_not_wording(extra,waived):
    # About Coffee web trials (06/12/2026): all six competitor-page rows failed intent and
    # grounded_presuppositions ("trang không thuộc About Coffee") while observed navigational.
    value,groups,labels=setup_case();candidate=copy.deepcopy({k:value[k] for k in ('brand_profile','topics','prompts')})
    class Reviewer(IntentStub):
        def json(self,**kwargs):
            if kwargs['name']=='prompt_quality_review':
                rows=json.loads(kwargs['user'])['candidates']
                judgments=[dict(id=r['id'],observed_intent=r['intent'],reason='',**{k:'pass' for k in CRITERIA}) for r in rows]
                for j in judgments:
                    if j['id']=='p16':
                        for k in ('intent','grounded_presuppositions',*extra): j[k]='fail'
                return dict(data=dict(judgments=judgments))
            return super().json(**kwargs)
    client=Reviewer(dict(groups=groups),candidate,labels=labels)
    if waived:
        result=generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True)
        assert result['quality_review']['waived_ids']==['p16'] and result['repairs']==0
        judgment=next(j for j in result['quality_review']['judgments'] if j['id']=='p16')
        assert judgment['waived']==['intent','grounded_presuppositions']
    else:
        with pytest.raises(PromptGenerationError) as failure:
            generate_prompts(demo_brand(),TOPICS,client,plan_with_model=True,review_quality=True,max_repairs=0)
        assert any(i['code']=='prompt_quality_mismatch' for i in failure.value.issues)
