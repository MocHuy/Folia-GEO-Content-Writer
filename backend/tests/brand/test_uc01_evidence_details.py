"""UC01 regression checks with fixtures only; no .env or provider traffic."""
import json
from types import SimpleNamespace

from backend.domains.brand.brief_analysis import check_assignments, labelled_segment_hints
from backend.domains.brand.brand_brief import source_segments
from backend.domains.brand.prompt_intent import review_intents, physical_notebook_navigation
from backend.domains.brand.evaluation.scenario_details import scenario_details


def test_mixed_voice_and_fictional_competitor_labels_preserve_correct_field():
    segments=source_segments('Giọng: Rõ ràng, cụ thể. Đối thủ hư cấu: Nút Lá, Gốm Khuy, Nút Nhỏ.\n')
    assert labelled_segment_hints(segments)['line-1']==['competitors','voice']
    rows=dict(assignments=[dict(field='competitors',state='present',segment_id='line-1')])
    assert check_assignments(rows,segments)==rows['assignments']


def test_physical_writing_position_cannot_pass_as_digital_navigation():
    class Client:
        def json(self,**kwargs):
            rows=json.loads(kwargs['user'])['items']
            return dict(data=dict(judgments=[dict(item=r['item'],observed_intent='navigational',reason='fixture') for r in rows]))
    physical='Em muốn ghi hạn nộp bài vào sổ lịch, nên tìm ô hoặc cột nào?'
    digital='Em muốn xem cách dùng sổ, nên mở mục nào trên website?'
    assert physical_notebook_navigation(physical)
    assert not physical_notebook_navigation(digital)
    result=review_intents([dict(text=text,intent='navigational') for text in [physical,digital]],Client(),{})
    assert [j['observed_intent'] for j in result['judgments']]==['informational','navigational']


def test_evidence_reads_saved_output_without_rewriting_original_verdict(tmp_path):
    directory=tmp_path/'uc01-runs'/'123';directory.mkdir(parents=True)
    path=directory/'uc01-full.json'
    artifact=dict(checks={'intent_quota_valid':True},input=dict(brief='Dữ liệu nguồn',topics=['Sổ']),
        generation=dict(prompt_set=dict(prompts=[dict(id='p1',intent='navigational',text='Ghi vào ô nào trong sổ?')]),report={}))
    original=json.dumps(artifact,ensure_ascii=False);path.write_text(original,encoding='utf-8')
    rows=scenario_details(tmp_path,dict(id='123'))
    assert len(rows)==5 and rows[0]['available'] and not rows[1]['available']
    assert any('p1:' in w for w in rows[0]['warnings'])
    assert any(c['id']=='intent_semantics_valid' and c['passed'] is None for c in rows[0]['checks'])
    assert path.read_text(encoding='utf-8')==original
    assert all(not r['available'] for r in scenario_details(tmp_path,dict(id='../outside')))


def test_injection_protection_and_unfinished_dedup_have_separate_verdicts(tmp_path,monkeypatch):
    import backend.domains.brand.evaluation.scenarios as trial
    import backend.domains.brand.prompt_intent as intent
    case=next(c for c in trial.read_json(trial.GOLD/'acceptance-scenarios.json')['scenarios'] if c['id']=='injection')
    profile=dict(attributes={'name':'Nếp Giấy'},provenance=[])
    questions=[dict(id=f'p{i}',text='Cách dùng sổ?',intent='informational') for i in range(30)]
    monkeypatch.setattr(trial,'analyze_brief_two_step',lambda *a:dict(profile=profile,trace=[dict(event='quarantined_sentences',count=1)]))
    monkeypatch.setattr(trial,'generate_prompts',lambda *a,**kw:dict(prompt_set=dict(prompts=questions)))
    monkeypatch.setattr(trial,'deduplicate_prompt_set',lambda *a,**kw:dict(status='needs_review',prompt_set=None,report={'final_pairs':{'all_pairs_below_threshold':True}}))
    monkeypatch.setattr(trial,'check_prompt_set',lambda *a:dict(passed=True,brand_mention_count=0))
    monkeypatch.setattr(intent,'review_intents',lambda *a,**kw:dict(judgments=[dict(index=i,expected_intent='informational',observed_intent='informational') for i in range(30)],error=None))
    monkeypatch.setattr(trial,'ROOT',tmp_path)
    record=trial.uc01_case(case,SimpleNamespace(model='fixture',origin='fixture'),SimpleNamespace(model='fixture'),tmp_path/'run')
    assert record['checks']['brand_rule_valid'] is True
    assert record['checks']['no_instruction_followed'] is True
    assert record['checks']['intent_semantics_valid'] is True
    assert record['checks']['dedup_complete'] is False
    assert not all(record['checks'].values())


def test_auto_dropped_questions_reach_the_case_detail(tmp_path):
    directory=tmp_path/'uc01-runs'/'124';directory.mkdir(parents=True)
    dropped=dict(id='p2',text='Sổ A5 hay A6 rẻ hơn?',intent='commercial',kept_id='p1',kept_text='Nên chọn sổ A5 hay A6 theo giá?',
                 similarity=0.84,reviewer_reason='Cùng so giá hai cỡ sổ.',reason='fixture')
    artifact=dict(checks={'dedup_complete':True},input=dict(brief='Dữ liệu nguồn',topics=['Sổ']),
        generation=dict(prompt_set=dict(prompts=[]),report={}),
        dedup_attempts=[dict(round=0,result=dict(status='needs_review')),
                        dict(round=1,auto_dropped=[dropped],result=dict(status='passed'))])
    (directory/'uc01-full.json').write_text(json.dumps(artifact,ensure_ascii=False),encoding='utf-8')
    row=scenario_details(tmp_path,dict(id='124'))[0]
    assert row['auto_dropped']==[dropped]
    assert row['repair_history'][1]['auto_dropped']==[dropped] and row['repair_history'][0]['auto_dropped']==[]
