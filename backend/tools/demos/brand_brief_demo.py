"""Explicit, exact-input B02 fixture. No provider, dotenv, or shared storage."""
import copy
import json

from backend.domains.brand.brand_brief import SOURCE_ID
from backend.domains.brand.brief_analysis import analyze_brief_two_step

DEMO_BRIEF = '''Tên thương hiệu: Mộc Trà.
Giọng thương hiệu: gần gũi, rõ ràng.
Sản phẩm: Trà hoa cúc 50 g.
Tuyên bố: Trà số 1 Việt Nam.
Không có tên gọi khác.'''


def demo_candidate():
    # Explicitly authored records, not a reconstruction/fallback for model errors.
    values = [('name', 'Mộc Trà'), ('voice', 'gần gũi, rõ ràng'),
              ('products', ['Trà hoa cúc 50 g']), ('claims', ['Trà số 1 Việt Nam']), ('aliases', [])]
    result = dict(scalar_records=[], string_list_records=[], persona_records=[], competitor_records=[], absent_records=[],
                  suggestions=[dict(field='audience', text='Bạn có muốn mô tả nhóm khách hàng pha trà tại nhà không?')])
    for index, (field, value) in enumerate(values):
        row = dict(field=field, source_id=SOURCE_ID, segment_id=f'line-{index + 1}', quote=DEMO_BRIEF.splitlines()[index])
        if field == 'aliases':
            result['absent_records'].append(row)
        else:
            row['value'] = value
            result['scalar_records' if field in ('name', 'voice') else 'string_list_records'].append(row)
    return result


class DemoBriefClient:
    origin = 'fixture'

    def json(self, *, user, **kwargs):
        value = json.loads(user)
        expected = [dict(id=f'line-{i+1}',text=line) for i,line in enumerate(DEMO_BRIEF.splitlines(keepends=True))]
        if kwargs.get('name') == 'brand_brief_routing':
            if value['source_segments'] != expected:
                raise ValueError('This routing fixture supports only the labelled demo.')
            return dict(data=demo_assignments(), usage=None)
        if 'brief' in value and value['brief'] != DEMO_BRIEF:
            raise ValueError('This fixture supports only the labelled demonstration brief.')
        if 'brief' not in value and (value.get('assignments') != demo_assignments()['assignments'] or value.get('source_segments') != expected):
            raise ValueError('This extraction fixture supports only labelled demo assignments.')
        return dict(data=copy.deepcopy(demo_candidate()),
                    usage=dict(inputTokens=0, outputTokens=0, totalTokens=0, latencyMs=0))


def run_demo():
    return analyze_brief_two_step(DEMO_BRIEF, DemoBriefClient())


def demo_assignments():
    return dict(assignments=[dict(field=field, state='confirmed_absent' if field == 'aliases' else 'present',
                                  segment_id=f'line-{i+1}')
                             for i, field in enumerate(('name','voice','products','claims','aliases'))])


if __name__ == '__main__':
    print(json.dumps(run_demo(), ensure_ascii=False, indent=2))
