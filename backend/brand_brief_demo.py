"""Explicit, exact-input B02 fixture. No provider, dotenv, or shared storage."""
import copy
import json

from .brand_brief import SOURCE_ID, analyze_brief

DEMO_BRIEF = '''Tên thương hiệu: Mộc Trà.
Giọng thương hiệu: gần gũi, rõ ràng.
Sản phẩm: Trà hoa cúc 50 g.
Tuyên bố: Trà số 1 Việt Nam.
Không có tên gọi khác.'''


def demo_candidate():
    attributes = dict(name='Mộc Trà', tagline=None, description=None, audience=None,
                      voice='gần gũi, rõ ràng', aliases=[], products=['Trà hoa cúc 50 g'],
                      forbidden=[], website_domains=[], personas=[], competitors=[],
                      claims=[dict(text='Trà số 1 Việt Nam', status='unverified', evidence_refs=[])])
    facts = {'/attributes/name': attributes['name'], '/attributes/voice': attributes['voice'],
             '/attributes/products/0': attributes['products'][0],
             '/attributes/claims/0/text': attributes['claims'][0]['text'],
             '/attributes/aliases': 'Không có tên gọi khác.'}
    provenance = []
    for path, quote in facts.items():
        start = DEMO_BRIEF.index(quote)
        provenance.append(dict(path=path, source_id=SOURCE_ID, quote=quote, start=start, end=start + len(quote)))
    return dict(attributes=attributes, provenance=provenance, confirmed_absent=['aliases'],
                missing_info=[], suggestions=[dict(field='audience', text='Bạn có muốn mô tả nhóm khách hàng pha trà tại nhà không?')])


class DemoBriefClient:
    origin = 'fixture'

    def json(self, *, user, **kwargs):
        if json.loads(user)['brief'] != DEMO_BRIEF:
            raise ValueError('This fixture supports only the labelled demonstration brief.')
        return dict(data=copy.deepcopy(demo_candidate()),
                    usage=dict(inputTokens=0, outputTokens=0, totalTokens=0, latencyMs=0))


def run_demo():
    return analyze_brief(DEMO_BRIEF, DemoBriefClient())


if __name__ == '__main__':
    print(json.dumps(run_demo(), ensure_ascii=False, indent=2))
