"""Fixture-only regressions; no provider use or hidden acceptance labels."""
import copy
import json
from types import SimpleNamespace
import pytest
from backend.domains.brand.prompt_conflict_repair import rewrite_conflicts, dedup_with_conflict_repair
from backend.prompt_generation_demo import demo_brand
from backend.tests.test_semantic_dedup import prompt_set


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
