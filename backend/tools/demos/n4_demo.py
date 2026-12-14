import copy
import json
from pathlib import Path

from backend.agent.content import now
from backend.domains.editorial.editor import JUDGE, RUBRIC, review_article
from backend.agent.retrieval import POLICY, snapshot
from backend.agent.writer import begin_run, outline_article, write_article
from backend.agent.writer_contracts import DRAFT, OUTLINE, draft_output
from backend.domains.publishing.contracts import FULL_EDITOR_SCHEMA
from backend.contracts.llm_contracts import validate


def sample():
    brand = {'name': 'Hiên Trà', 'voice': 'Gần gũi, điềm đạm, xưng mình - bạn.',
             'pronouns': 'mình - bạn', 'forbidden': 'chữa bệnh, tốt nhất', 'approvedClaims': []}
    source = snapshot({'id': 'tea-guide', 'title': 'Nguồn tự biên soạn cho demo N4',
                       'content': 'Dụng cụ pha trà cần được làm sạch và để khô trước khi dùng.',
                       'collection': 'Demo N4', 'domain': 'local', 'updatedAt': '2026-11-09T00:00:00Z',
                       'origin': 'self-authored-fixture', 'originalUrl': None})
    prompts = [{'id': 'p1', 'text': 'Pha trà tại nhà như thế nào?'}]
    outline = {'title': 'Pha trà tại nhà theo khẩu vị của bạn',
               'meta_description': 'Pha trà tại nhà với hướng dẫn chọn dụng cụ, chuẩn bị nguyên liệu và điều chỉnh hương vị phù hợp với thói quen của bạn.',
               'primary_keyword': 'pha trà', 'secondary_keywords': ['dụng cụ'], 'target_prompts': prompts,
               'sections': [{'id': 'prepare', 'heading': 'Pha trà với dụng cụ sẵn có', 'level': 2,
                             'answer_first': 'Bạn có thể bắt đầu bằng dụng cụ sạch và nguyên liệu có nhãn rõ ràng.',
                             'points': ['Chuẩn bị', 'Điều chỉnh khẩu vị'], 'format': 'table',
                             'needs_citation': False, 'target_prompt_ids': ['p1']}],
               'faq': [{'question': question, 'target_prompt_ids': []} for question in [
                   'Chọn cốc thế nào?', 'Có cần cân nguyên liệu?', 'Làm sạch bình ra sao?', 'Điều chỉnh hương vị thế nào?']]}
    passages = [
        'Bạn có thể bắt đầu bằng dụng cụ sạch và nguyên liệu có nhãn rõ ràng. Hãy đọc hướng dẫn trên bao bì, chuẩn bị nước phù hợp và thử từng thay đổi nhỏ để tìm hương vị mình thích.',
        'Khi chọn cốc, bạn nên chú ý khả năng chịu nhiệt và cảm giác cầm nắm. Một chiếc cốc dễ làm sạch giúp việc chuẩn bị thuận tiện hơn. Không cần mua thêm dụng cụ nếu đồ đang có vẫn đáp ứng hướng dẫn sử dụng.',
        'Mỗi loại nguyên liệu có đặc điểm riêng về mùi và vị. Bạn nên xem tên thành phần trước khi phối trộn. Nếu chưa quen một hương vị, hãy thử riêng để dễ nhận biết cảm nhận của mình thay vì thay đổi nhiều thành phần cùng lúc.',
        'Sau khi uống, bạn có thể ghi lại điều mình muốn thay đổi cho lần tiếp theo. Ghi chú ngắn về hương thơm, độ đậm và cảm giác khi uống sẽ hữu ích hơn việc cố làm giống khẩu vị của người khác.',
        'Việc chuẩn bị có thể trở thành một thói quen gọn gàng trong ngày. Bạn nên sắp xếp dụng cụ ở vị trí dễ lấy, giữ nơi pha khô ráo và kiểm tra tình trạng nguyên liệu trước khi dùng. Đừng sử dụng đồ có dấu hiệu hỏng.',
    ]
    # Distinct offline guidance, not repeated padding to meet the length rule.
    passages += [
        'Trước khi bắt đầu, bạn hãy chọn một góc bàn đủ chỗ cho cốc và bình nước. Đặt vật dễ đổ cách xa mép bàn, cất những món chưa cần dùng và giữ lối đi thông thoáng. Nếu pha tại văn phòng, bạn nên hỏi trước về khu vực dùng chung để không chiếm chỗ của đồng nghiệp. Hoàn tất việc chuẩn bị rồi mới mang nước tới bàn.',
        'Với người mới, bạn có thể ghi riêng những điều mình muốn thử trong lần pha kế tiếp. Chẳng hạn, chọn một loại cốc khác hoặc thay cách phục vụ, thay vì điều chỉnh nhiều thứ cùng lúc. Cuốn ghi chép chỉ dùng để lưu cảm nhận cá nhân và giúp bạn nhớ lựa chọn đã thử. Không cần xem trải nghiệm của mình là kết quả áp dụng cho mọi người.',
        'Khi mời khách, hãy hỏi sở thích trước khi lựa chọn nguyên liệu. Bạn có thể để riêng phần tạo vị để từng người tự quyết định có sử dụng hay không. Chuẩn bị thêm một chiếc thìa sạch cho mỗi món dùng chung và thu dọn ngay vật không còn cần thiết. Cách tổ chức buổi trà nên phù hợp với không gian và số người tham dự thực tế.',
        'Bạn nên đọc nhãn nguyên liệu trước khi quyết định dùng cho một người có yêu cầu ăn uống riêng. Nếu thông tin trên bao bì chưa rõ, hãy hỏi người đó hoặc liên hệ nơi bán thay vì tự suy đoán. Giữ lại bao bì cho tới khi buổi pha kết thúc để dễ đối chiếu tên sản phẩm. Đừng giới thiệu một lựa chọn là phù hợp khi bạn chưa có căn cứ.',
        'Sau khi rót, bạn có thể dùng đĩa lót phù hợp với cốc đang có để giữ mặt bàn gọn gàng. Hãy chọn vị trí đặt đồ uống thuận tiện, không chắn bàn phím hoặc giấy tờ. Nếu phải di chuyển sang phòng khác, ưu tiên mang theo từng món trong khả năng kiểm soát của mình. Nhờ người khác hỗ trợ khi cần thay vì cố cầm quá nhiều đồ cùng lúc.',
        'Một buổi pha thử có thể bắt đầu từ những dụng cụ bạn đã quen dùng. Bạn không cần mua thêm phụ kiện chỉ để làm giống hình minh họa trên mạng. Trước khi chọn món mới, hãy ghi rõ điều bất tiện mà dụng cụ hiện tại chưa giải quyết được. Đọc hướng dẫn sản phẩm và kiểm tra kích thước thực tế sẽ giúp bạn cân nhắc lựa chọn phù hợp với nhu cầu của mình.',
        'Nếu muốn lưu lại cách trình bày, bạn hãy chụp ảnh góc bàn trước khi thu dọn. Bức ảnh có thể là ghi chú cho lần chuẩn bị sau, nhưng không thay thế hướng dẫn sử dụng dụng cụ. Bạn cũng có thể đánh dấu những vật thường bị bỏ quên vào danh sách riêng. Chỉ giữ các ghi chú có ích cho thói quen của mình, không cần biến buổi trà thành một quy trình quá cầu kỳ.',
        'Khi kết thúc, hãy phân loại đồ cần rửa và vật cần cất lại trước khi dọn mặt bàn. Làm sạch từng món theo hướng dẫn của nhà sản xuất rồi để ở nơi phù hợp. Kiểm tra xem còn nguyên liệu hoặc vật dụng dùng chung nào cần trả lại đúng chỗ hay không. Nếu đang ở văn phòng, hãy dành thời gian khôi phục khu vực pha về trạng thái gọn gàng cho người dùng tiếp theo.',
        'Bạn có thể chia sẻ trải nghiệm với người cùng sở thích bằng cách mô tả rõ dụng cụ và lựa chọn mình đã dùng. Tránh biến cảm nhận cá nhân thành lời khẳng định về sức khỏe hay chất lượng của mọi sản phẩm. Khi được hỏi điều chưa biết, hãy nói rõ giới hạn thông tin thay vì đoán câu trả lời. Một cuộc trò chuyện hữu ích có thể kết thúc bằng câu hỏi cho lần tìm hiểu sau.',
    ]
    block = lambda text: {'text': text, 'citations': []}
    draft = {key: copy.deepcopy(outline[key]) for key in ['title', 'meta_description', 'primary_keyword', 'secondary_keywords']}
    draft.update(excerpt=block('Bạn có thể chuẩn bị một tách trà phù hợp khẩu vị từ những dụng cụ sẵn có.'),
                 faq_intro=block('Bạn nên chọn dụng cụ phù hợp, đọc hướng dẫn nguyên liệu và điều chỉnh hương vị theo cảm nhận của mình.'),
                 missing_info=[],
                 sections=[{'id': 'prepare', 'heading': outline['sections'][0]['heading'], 'level': 2,
                            'format': 'table',
                            'target_prompt_ids': ['p1'], 'paragraphs': [block(p) for p in passages],
                            'list': [block('Xem thêm [kho hướng dẫn](/articles/tea-basics).')],
                            'table': [[block('Dụng cụ'), block('Cách chọn')], [block('Cốc'), block('Dễ cầm và chịu nhiệt')]]}],
                 faq=[{'question': f['question'], 'answer': block('Bạn nên xem hướng dẫn của nhà sản xuất và chọn cách phù hợp với dụng cụ đang có.'),
                       'target_prompt_ids': []} for f in outline['faq']])
    return {'mode': 'fixture', 'brand': brand, 'sources': [source], 'outline': outline, 'draft': draft}


class FixtureClient:
    model = 'fixture'

    def __init__(self, data=None):
        self.data = data or sample()

    def json(self, **request):
        if request['name'] == 'geo_outline':
            data = self.data['outline']
        elif request['name'] == 'article_categories':
            data = {'categories': ['lối_sống']}  # Offline fixture, not model classification.
        elif request['name'] == 'geo_draft':
            data = draft_output(self.data['draft']) if request.get('schema', {}).get('properties', {}).get('sections', {}).get('type') == 'object' else self.data['draft']
        else:
            data = {'items': [{'rule_id': key, 'passed': True, 'location': 'article',
                               'message': 'Nhận xét mẫu từ stub, chưa gọi LLM.', 'suggestion': ''} for key in RUBRIC]}
            if 'reviews' in request.get('schema', {}).get('properties', {}):
                data = {'reviews': {item['rule_id']: {key: value for key, value in item.items() if key != 'rule_id'} for item in data['items']}}
        return {'data': copy.deepcopy(data), 'model': self.model, 'usage': {'totalTokens': 0}}


def run_demo():
    data = sample()
    client = FixtureClient(data)
    article = {'id': 'n4-fixture', 'title': data['outline']['title'], 'keyword': 'pha trà', 'engine': 'demo',
               'status': 'review', 'score': None, 'claims': [], 'author': 'Demo N4', 'model': 'fixture',
               'createdAt': now(), 'updatedAt': now(), 'progress': 100, 'intent': 'informational',
               'targetPrompts': data['outline']['target_prompts'], 'brandSnapshot': data['brand'],
               'evidenceSources': data['sources'], 'sourceIds': ['tea-guide'], 'content': [], 'contentVersion': 0}
    begin_run(article)

    def call(node, system, payload, schema, name, max_tokens, validate_output=None):
        response = client.json(system=POLICY + '\n' + system, user=json.dumps(payload, ensure_ascii=False), schema=schema, name=name, maxTokens=max_tokens)
        result = validate(schema, response['data'])
        if validate_output:
            validate_output(result)
        article.setdefault('writerTrace', []).append({'node': node, 'mode': 'fixture', 'input': payload, 'output': copy.deepcopy(result)})
        return result

    outline_article(article, call)
    write_article(article, call)
    article['editorReview'], article['writerValidation'] = review_article(article, call, fixture=True)
    article['wordCount'] = article['writerValidation']['wordCount']
    return article


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--export-contracts', action='store_true')
    args = parser.parse_args()
    result = run_demo()
    root = Path('backend/assets/contracts/n4') if args.export_contracts else Path('.local/n4-demo')
    root.mkdir(parents=True, exist_ok=True)
    files = {'sample.json': sample(), 'article.fixture.json': result}
    if args.export_contracts:
        files.update({'OutlinePlan.schema.json': OUTLINE, 'ArticleDraft.schema.json': DRAFT,
                      'EditorJudge.schema.json': JUDGE, 'EditorReview.schema.json': FULL_EDITOR_SCHEMA})
    for name, value in files.items():
        (root / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'mode': 'fixture', 'providerCalls': 0, 'output': str(root),
                      'score': result['editorReview']['score'], 'verdict': result['editorReview']['verdict'],
                      'issues': result['writerValidation']['issues']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
