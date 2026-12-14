
from backend.paths import ROOT as PROJECT_ROOT
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = PROJECT_ROOT / 'scripts' / 'uc01_scoring_sheet.py'


def load():
    spec = importlib.util.spec_from_file_location('uc01_scoring_sheet', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def artifact(final=True):
    prompts = [dict(id=f'p{i}', text=f'Câu {i} | có gạch?', intent=intent, topic='Chủ đề A.', persona='persona-2',
                    mentions_brand=i == 1)
               for i, intent in enumerate(['informational', 'navigational', 'commercial', 'transactional'], 1)]
    return dict(case_id='full', model='stub', input=dict(brief='Tên thương hiệu: Hư Cấu.\nSản phẩm: món A.',
                                                         topics=['Chủ đề A.']),
                extraction=dict(profile=dict(attributes=dict(
                    name='Hư Cấu', personas=[dict(id='persona-1', name='Người một', need='x'),
                                             dict(id='persona-2', name='Người hai', need='y')],
                    competitors=[dict(id='c1', name='Đối Thủ', aliases=[])]))),
                generation=dict(quality_review=dict(judgments=[dict(id='p1', reason='LÝ DO CỦA MODEL')])),
                dedup=dict(prompt_set=dict(prompts=prompts)) if final else dict(status='needs_review'))


def test_sheet_lists_final_questions_without_model_verdicts(tmp_path):
    source = tmp_path / 'uc01-full.json'
    source.write_text(json.dumps(artifact(), ensure_ascii=False), encoding='utf-8')
    output = tmp_path / 'sheet.md'
    load().main([str(source), str(source), '--output', str(output)])
    text = output.read_text(encoding='utf-8')
    assert text.count('| p1 |') == 2 and '## Bộ 2: Hư Cấu' in text
    assert '| p1 | Câu 1 \\| có gạch? | TT | T1 | P2 | Có |' in text
    assert '| p4 | Câu 4 \\| có gạch? | GD | T1 | P2 | Không |' in text
    assert 'LÝ DO CỦA MODEL' not in text and 'Số câu đạt cả bốn tiêu chí (bộ 1): ___/4' in text


def test_sheet_refuses_a_case_without_a_final_set(tmp_path):
    source = tmp_path / 'uc01-full.json'
    source.write_text(json.dumps(artifact(final=False), ensure_ascii=False), encoding='utf-8')
    with pytest.raises(SystemExit, match='không có bộ câu cuối'):
        load().main([str(source), '--output', str(tmp_path / 'sheet.md')])
