import copy
import re
from uuid import uuid4

from ...agent.article_text import blocks, locations
from ...agent.schemas import STR, obj
from ...agent.writer import model_context
from ...agent.writer_contracts import has_numeric_evidence
from backend.domains.publishing.contracts import normalize_editor_review
from backend.storage.publication_repository import revision_data
from backend.contracts.llm_contracts import ProviderError, validate
from ...shared.crypto_utils import content_hash
from .validators import validate_article

RUBRIC_VERSION = 'n4-editor-v6'
RUBRIC = {
    'geo-direct-answer': ('geo', 'Chấm riêng đoạn đầu ngay sau mỗi H2. Không dùng đoạn sau để bù. Chỉ cần một H2 mà đoạn đầu hứa sẽ giải thích, nêu bối cảnh hoặc câu hỏi thay cho câu trả lời cụ thể thì không đạt. Chỉ đúng đoạn đầu đó. Không đánh trượt vì cách xưng hô theo brand.'),
    'geo-prompt-quality': ('geo', 'Nội dung trả lời đúng intent của prompt trong phạm vi nguồn có sẵn. Không bắt thêm nhiệt độ, thời gian hoặc giá nếu nguồn không có. Nếu thiếu dữ liệu khiến không thể trả lời, đánh revise và đề nghị bổ sung nguồn, không đề xuất số liệu tự nghĩ ra.'),
    'geo-entities': ('geo', 'Chủ thể, thành phần và dụng cụ được gọi tên rõ ràng, không dùng đại từ gây nhầm nghĩa. Tên loại như ấm, cốc, bình lọc là hợp lệ; không bắt thêm thương hiệu, model hoặc mã sản phẩm chưa có trong đầu vào.'),
    'brand-voice': ('brand', 'So với voice trong brand profile: xét cả đoạn lệch giọng dù các đoạn còn lại phù hợp. Lời ra lệnh, lời miệt thị hoặc lặp từ đến mức gượng gạo có thể lệch giọng dù cách xưng hô đúng. Một đoạn có thể vi phạm nhiều tiêu chí; không bỏ qua giọng văn vì đã ghi nhận lỗi tuân thủ. Thiếu profile thì không đạt.'),
    'brand-claims': ('brand', 'Chỉ xét khẳng định về chính thương hiệu hoặc sản phẩm của thương hiệu đang xuất hiện trong bài. Không tính dựa trên claim chỉ có trong hồ sơ, hướng dẫn chung hoặc lời chê đối thủ. Khi không đạt, bắt buộc trích nguyên văn câu vi phạm trong dấu ngoặc kép ở message và chọn vị trí chứa câu đó. Nếu bài không nêu claim thương hiệu vượt quyền, mục này đạt.'),
    'compliance-competitors': ('compliance', 'Không bôi nhọ, hạ thấp hoặc so sánh tuyệt đối thiếu nguồn với đối thủ. So sánh trung tính có nguồn được phép.'),
}
JUDGE = obj({'items': {'type': 'array', 'minItems': len(RUBRIC), 'maxItems': len(RUBRIC), 'items': obj({
    'rule_id': {'type': 'string', 'enum': list(RUBRIC)}, 'passed': {'type': 'boolean'},
    'location': {**STR, 'maxLength': 2000}, 'message': {'type': 'string', 'minLength': 1, 'maxLength': 1800},
    'suggestion': {'type': 'string', 'maxLength': 1800},
})}})


def judge_schema(article):
    fields = copy.deepcopy(JUDGE['properties']['items']['items']['properties'])
    fields.pop('rule_id')
    fields['location']['enum'] = sorted(locations(article))
    return obj({'reviews': obj({rule: copy.deepcopy(obj(fields)) for rule in RUBRIC})})


def judgment_items(value, article):
    validate(judge_schema(article), value, 'Editor response')
    return {'items': [{'rule_id': rule, **copy.deepcopy(value['reviews'][rule])} for rule in RUBRIC]}


def validate_judgment(raw, article):
    items = raw['items']
    if len(items) != len(RUBRIC) or {i['rule_id'] for i in items} != set(RUBRIC):
        raise ProviderError('invalid_output', 'Editor phải đánh giá mỗi tiêu chí rubric đúng một lần.')
    allowed = locations(article)
    sources = article.get('evidenceSources', [])
    quantity_pattern = r'\d+(?:[.,]\d+)?\s*(?:°\s*[Cc]|độ(?:\s*C)?|ml\b|lít\b|mg\b|kg\b|gram\b|phút\b|giờ\b|%|đồng\b|VND\b)'
    known = {re.sub(r'\s+', '', value).casefold() for _, text in blocks(article) for value in re.findall(quantity_pattern, text, re.I)}
    for item in items:
        if item['location'] not in allowed or not item['message'].strip() or not item['passed'] and not item['suggestion'].strip():
            raise ProviderError('invalid_output', 'Editor cần finding có vị trí hợp lệ và gợi ý sửa cụ thể.')
        suggested = {re.sub(r'\s+', '', value).casefold() for value in re.findall(quantity_pattern, item['suggestion'], re.I)}
        if not has_numeric_evidence(sources) and suggested - known:
            raise ProviderError('invalid_output', 'Gợi ý Editor tự thêm số liệu không có nguồn; hãy yêu cầu bổ sung nguồn hoặc diễn đạt định tính.',
                                details=[{'path': f"reviews.{item['rule_id']}.suggestion", 'rule': 'grounded_feedback',
                                          'expected': 'Không đưa số liệu mới khi evidence không có số liệu.'}])


def quoted_passages(message, minimum_words):
    quotes = re.findall(r"""["“]([^"”\n]+)["”]|[‘']([^’'\n]+)[’']""", message)
    return {part for quote in quotes for part in quote if len(part.split()) >= minimum_words}


def positions_for_quotes(message, text_by_location, *, minimum_words=8):
    return {path for path, text in text_by_location.items()
            if any(quote in text for quote in quoted_passages(message, minimum_words))}


def ground_brand_claim(item, text_by_location):
    matches = positions_for_quotes(item['message'], text_by_location, minimum_words=5)
    if item['location'] in matches:
        return
    if matches:
        item['location'] = next(iter(matches)) if len(matches) == 1 else 'article'
        return
    # A claim may be in the brand snapshot but absent from the article. An
    # ungrounded model allegation must not block the article or reach Writer.
    item.update(passed=True, location='article', message='Không ghi nhận lỗi khẳng định thương hiệu có câu dẫn xác thực trong bài.',
                suggestion='')


def resolve_finding_location(rule_id, location, message, text_by_location):
    if rule_id in {'brand-voice', 'compliance-competitors', 'geo-entities'}:
        matching = positions_for_quotes(message, text_by_location)
        if len(matching) == 1 and location not in matching:
            return next(iter(matching))
    if location == 'article':
        mentioned = set(re.findall(r'\bcontent\.\d+(?:\.\w+)+', message))
        if len(mentioned) == 1 and mentioned <= text_by_location.keys():
            location = mentioned.pop()
        elif not mentioned:
            quotes = re.findall(r'''"([^"\n]+)"|'([^'\n]+)'|“([^”\n]+)”|‘([^’\n]+)’''', message)
            excerpts = [part for quote in quotes for part in quote if len(part.split()) >= 8]
            matching = {path for path, text in text_by_location.items() if any(excerpt in text for excerpt in excerpts)}
            if len(matching) == 1:
                location = matching.pop()

    # Answer-first refers to the opening paragraph when the section has one.
    if rule_id == 'geo-direct-answer' and location.endswith('.heading'):
        paragraph = location.removesuffix('.heading') + '.paragraphs.0'
        if paragraph in text_by_location:
            return paragraph
    return location


def review_article(article, call, related=(), comparison_sources=None, fixture=False):
    snapshot = copy.deepcopy(article)
    context = model_context(snapshot, 'editor')
    validation = validate_article(snapshot, related, comparison_sources)
    rules = []
    for rule in validation['checks']:
        failures = [i for i in validation['issues'] if i['rule_id'] == rule['rule_id']
                    and (rule['rule_id'] != 'brand-pronouns' or i['severity'] == 'error')]
        first = failures[0] if failures else None
        rules.append({**rule, 'passed': not failures, 'method': 'rule',
                      'location': first['location'] if first else 'article',
                      'message': first['message'] if first else 'Đạt quy tắc.',
                      'suggestion': first['suggestion'] if first else ''})
    raw = call(
        'editor', 'Bạn là Editor & SEO Optimizer, đánh giá TOÀN BÀI theo rubric. '
        'Chỉ đánh giá sáu tiêu chí trong rubric, không thay kết quả rule. '
        'Không sửa bài, không gọi tool. Nếu thiếu dữ liệu cần thiết để đánh giá một tiêu chí thì passed=false và nêu dữ liệu cần bổ sung. '
        'Không tự đề xuất số liệu, nhãn hiệu hoặc model sản phẩm chưa có trong đầu vào. '
        'Rà soát nội dung lặp giữa đoạn văn và danh sách. Với khoảng số liệu khác nhau, yêu cầu làm rõ '
        'mẫu sản phẩm và điều kiện đo; không tự ghép thành một kết luận chung hoặc tạo nhóm sản phẩm mới. '
        'Trả duy nhất object reviews có đúng sáu key rule ID trong rubric. '
        'Mỗi key có passed (boolean), location, message, suggestion. '
        'Chép nguyên văn location từ danh sách. Khi không đạt, suggestion phải có cách sửa cụ thể. '
        'Trích nguyên văn đoạn gây lỗi trong dấu ngoặc kép ở message cho lỗi brand-voice, brand-claims và compliance-competitors khi có đoạn cụ thể. '
        'Hãy kiểm tra geo-direct-answer qua opening_blocks trước, không dùng nội dung đoạn sau để bù. '
        'Một claim chỉ có trong brand, không xuất hiện trong bài, không phải lỗi brand-claims. '
        'Không trả items, score, verdict, group hoặc method; server tự tổng hợp các trường này.',
        {'article': {k: snapshot.get(k) for k in ['title', 'excerpt', 'intent', 'content', 'metaDescription', 'citations', 'faq']},
         'opening_blocks': [
             {'heading': section['heading'], 'opening': (section.get('paragraphs') or [''])[0],
              'location': f"content.{i}.paragraphs.0" if section.get('paragraphs') else f"content.{i}.heading"}
             for i, section in enumerate(snapshot.get('content', [])) if section.get('level', 2) == 2
         ],
         'brand': snapshot.get('brandSnapshot', {}), 'target_prompts': snapshot.get('targetPrompts', []),
         'missing_info': snapshot.get('writerMissingInfo', []),
         'numeric_data_available': has_numeric_evidence(snapshot.get('evidenceSources', [])),
         'evidence': context['sources'], 'continuity': context['continuity'], 'rule_results': rules,
         'rubric': {key: value[1] for key, value in RUBRIC.items()}, 'locations': sorted(locations(snapshot))},
        judge_schema(snapshot), 'geo_editor', 4500,
        validate_output=lambda value: validate_judgment(judgment_items(value, snapshot), snapshot))
    judged = judgment_items(raw, snapshot)
    text_by_location = dict(blocks(snapshot))
    text_by_location['metaDescription'] = snapshot.get('metaDescription') or ''
    for item in judged['items']:
        if item['passed']:
            continue
        if item['rule_id'] == 'brand-claims':
            ground_brand_claim(item, text_by_location)
        else:
            item['location'] = resolve_finding_location(item['rule_id'], item['location'], item['message'], text_by_location)
    items = rules + [{**item, 'group': RUBRIC[item['rule_id']][0], 'method': 'llm'} for item in judged['items']]
    scores = {group: 100 * sum(i['passed'] for i in items if i['group'] == group) / sum(i['group'] == group for i in items)
              for group in ['seo', 'geo', 'brand', 'compliance']}
    score = round(sum(scores.values()) / 4, 2)
    compliance = all(i['passed'] for i in items if i['group'] == 'compliance')
    passed = validation['passed'] and score >= 80 and min(scores.values()) >= 60 and compliance
    passed = passed and all(i['passed'] for i in items if i['rule_id'] in {'geo-direct-answer', 'geo-prompt-quality', 'brand-claims'})
    report = normalize_editor_review({
        'contractVersion': 2, 'id': str(uuid4()),
        'revisionId': revision_data(snapshot, snapshot.get('brandSnapshot', {}))['revisionId'],
        'contentHash': content_hash(snapshot), 'rubricVersion': RUBRIC_VERSION,
        'score': score, 'verdict': 'pass' if passed else 'revise', 'compliance': compliance,
        'method': 'fixture' if fixture else 'mixed', 'items': items,
    }, snapshot)
    return report, validation
