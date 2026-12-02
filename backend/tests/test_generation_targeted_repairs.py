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
    slots=[dict(topic=r['topic'],persona=r['persona'],aspect=f"Aspect {i}",answer_goal=f"Goal {i}",intent=r['intent']) for i,r in enumerate(value['prompts'])]
    groups={intent:[{k:r[k] for k in ('topic','persona','aspect','answer_goal')} for r in slots if r['intent']==intent] for intent in ('informational','navigational','commercial','transactional')}
    labels={r['answer_goal']:r['intent'] for r in slots};labels.update({r['text']:r['intent'] for r in value['prompts']})
    return value,groups,labels


def test_persona_mismatch_is_rewritten_with_plan_binding_and_other_rows_preserved():
    value,groups,labels=setup_case();candidate={k:value[k] for k in ('brand_profile','topics','prompts')};bad=copy.deepcopy(candidate)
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
    candidate['prompts'][0]['text']='Cách ghi để dễ phết lại là gì?';labels[candidate['prompts'][0]['text']]='informational'
    replacement=dict(text='Cách ghi chú để dễ đọc lại sau buổi học là gì?',keywords=['ghi chú'])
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
