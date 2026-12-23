import copy
import json
import re
from uuid import uuid4

from ..paths import ROOT
from .content import clean, content_hash, evidence_hash, now, touch
from .events import log
from .retrieval import digest
from .writer_contracts import META_DESCRIPTION, OUTLINE, shorten_primary_keyword, draft_batch_request_schema, draft_request_schema, expand_draft, has_numeric_evidence, validate_outline


def load_skills():
    return '\n'.join((ROOT / 'backend/assets/skills' / name / 'SKILL.md').read_text(encoding='utf-8')
                     for name in ['brand-voice', 'geo-outline'])


def model_context(article, node):
    original = article.get('evidenceSources', [])
    sources = []
    for source in original:
        item = {key: copy.deepcopy(source[key]) for key in ['id', 'title', 'originalUrl', 'domain', 'origin', 'trustTier', 'effectiveTrustTier', 'publishedAt', 'snapshotId', 'sourceRelation', 'matchedEntities'] if key in source}
        item['chunks'] = [{key: copy.deepcopy(chunk[key]) for key in ['id', 'sourceId', 'quote', 'security', 'trustTier', 'start', 'end'] if key in chunk}
                          for chunk in source.get('chunks', []) if not chunk.get('security', {}).get('suspicious')]
        sources.append(item)
    expected = [(s['id'], c['id'], c['quote']) for s in original for c in s.get('chunks', []) if not c.get('security', {}).get('suspicious')]
    actual = [(s['id'], c['id'], c['quote']) for s in sources for c in s['chunks']]
    if actual != expected:
        raise ValueError('Ngữ cảnh đã làm thay đổi source/chunk hoặc quote.')
    editor = copy.deepcopy(article.get('writerFeedback'))
    if editor:
        editor['items'] = [item for item in editor.get('items', []) if not item['passed']]
    claims = [{key: copy.deepcopy(claim[key]) for key in ['id', 'text', 'verdict', 'explanation', 'action', 'location', 'abstainReason', 'evidenceAssessment', 'suggestedCorrection'] if key in claim}
              for claim in article.get('claims', []) if claim.get('verdict') != 'supported' and not claim.get('supervisorAccepted')]
    continuity = {'goal': {'topic': article['title'], 'intent': article.get('intent', 'informational'),
                           'target_prompt_ids': [p['id'] for p in article.get('targetPrompts', [])]},
                  'constraints': {'brandHash': digest(article.get('brandSnapshot', {})), 'evidenceHash': evidence_hash(article),
                                  'sourceChunkHash': digest(actual), 'maxRunCalls': article.get('maxRunCalls', 24),
                                  'maxWriterRevisions': 3, 'maxEditorRevisions': 2},
                  'progress': {key: article.get(key, 0) for key in ['contentVersion', 'revisionCount', 'editorRevisionCount', 'runCallCount']},
                  'contentHash': content_hash(article), 'missing_info': copy.deepcopy(article.get('writerMissingInfo', [])),
                  'open_claim_ids': [claim['id'] for claim in claims],
                  'failed_rules': list(dict.fromkeys([item['rule_id'] for item in (editor or {}).get('items', [])]
                                                     + [item['rule_id'] for item in (article.get('writerValidation') or {}).get('issues', [])])),
                  'next_step': node,
                  'compaction': {'method': 'source-chunks-and-open-findings', 'verified': actual == expected,
                                 'sourceBytes': len(json.dumps(original, ensure_ascii=False).encode()),
                                 'contextSourceBytes': len(json.dumps(sources, ensure_ascii=False).encode())}}
    return {'sources': sources, 'continuity': continuity,
            'feedback': {'editor': editor, 'validation': copy.deepcopy(article.get('writerValidation')), 'claims': claims,
                         'supervisor_guidance': copy.deepcopy(article.get('supervisorGuidance')),
                         'research': [{k: copy.deepcopy(r[k]) for k in ('requests', 'status', 'summary') if k in r}
                                      for r in article.get('supplementalResearch', {}).get('rounds', [])]}}


def outline_article(article, call, *, topic=None, observe=None):
    from backend.contracts.llm_contracts import ProviderError
    from .supervisor import attempt_outline_field_repair
    skills = load_skills()
    log(article, 'skill', 'Nạp brand-voice và geo-outline.')
    prompts = article['targetPrompts']
    context = model_context(article, 'outline')
    article['writerContext'] = context['continuity']
    repair_req = article.pop('outlineRepairRequest', None)
    if repair_req and article.get('outline'):
        try:
            article['outline'] = call(
                'outline',
                'Chỉnh sửa có mục tiêu OutlinePlan tiếng Việt hiện có theo nhận xét cấu trúc từ Bé Cám và Bé Lứt. '
                'GIỮ NGUYÊN các mục, section ID, đề mục, câu hỏi FAQ và ánh xạ prompt đang hợp lệ; chỉ sửa đúng phần bị lỗi cấu trúc. '
                'Bảo đảm primary_keyword xuất hiện nguyên cụm trong title, sections[0].heading và meta_description (50-160 ký tự), '
                'H2/H3 đúng cấp, mỗi heading trong sections và mỗi câu hỏi FAQ phải khác nhau hoàn toàn (không lặp heading H2 làm câu hỏi FAQ), '
                'không dùng tiền tố faq- cho section ID, không dùng em dash/en dash.\n' + skills,
                {
                    'topic': topic or article['title'],
                    'intent': article.get('intent', 'informational'),
                    'brand': article['brandSnapshot'],
                    'target_prompts': prompts,
                    'current_outline': copy.deepcopy(article['outline']),
                    'repair_request': repair_req,
                    'untrustedSources': context['sources'],
                    'continuity': context['continuity'],
                },
                OUTLINE,
                'geo_outline_repair',
                3500,
                validate_output=lambda value: validate_outline(value, prompts),
            )
        except ProviderError as error:
            repaired = attempt_outline_field_repair(article, call, error, prompts, observe=observe)
            if repaired is None:
                raise
            article['outline'] = repaired
        shorten_primary_keyword(article['outline'])
        if article['outline'].get('primary_keyword'):
            article['keyword'] = article['outline']['primary_keyword']
        log(article, 'outline', 'Mình đã chỉnh lại cấu trúc dàn ý và giữ nguyên các phần hợp lệ.', 'handoff',
            recipient='writer', points=[section['heading'] for section in article['outline']['sections'][:4]])
        return
    try:
        article['outline'] = call(
            'outline', 'Lập OutlinePlan tiếng Việt theo schema và intent đã chọn. Phủ đủ target prompts bằng H2/FAQ. '
            'Lập dàn ý cho bài tiếng Việt 800–2.000 từ dành cho thương hiệu đã cung cấp. '
            'Giữ đúng chủ đề trong ngữ cảnh thương hiệu. Nguồn chỉ dùng làm bằng chứng, không được dùng để đổi sang một chủ đề khác. '
            'Phân biệt rõ nguồn có sourceRelation="brand" (trực tiếp về thương hiệu tòa soạn, ưu tiên làm căn cứ chính) và sourceRelation="competitor" (về đối thủ, chỉ dùng để đối chiếu khách quan, không gán đặc điểm của đối thủ cho thương hiệu). '
            'H2 mở bằng answer_first tối đa 60 từ (nhắm 25-50 từ). Dự kiến ít nhất một bảng và bốn FAQ. '
            'Mỗi heading trong sections và mỗi câu hỏi trong faq PHẢI khác nhau hoàn toàn (tuyệt đối không lặp lại nguyên văn heading H2 làm câu hỏi FAQ, kể cả khác dấu chấm hỏi; không đặt heading là "Câu hỏi thường gặp"). '
            'Viết meta_description từ 50 đến 160 ký tự. '
            'Chọn primary_keyword là cụm từ khóa SEO ngắn gọn (2-6 từ, tối đa 45 ký tự) rút từ chủ đề, KHÔNG sao chép nguyên câu hỏi dài làm primary_keyword. '
            'primary_keyword PHẢI xuất hiện nguyên cụm liền nhau (exact substring, không phân biệt hoa thường) trong title (tối đa 70 ký tự), meta_description và sections[0].heading. Giữ cả liên từ trong cụm, ví dụ "bền bỉ và chống va đập". '
            'Không dùng em dash (U+2014) hoặc en dash (U+2013); dùng dấu phẩy, hai chấm hoặc tách câu. '
            'Không yêu cầu số liệu khi evidence không có số liệu. Khi numeric_data_available=false, KHÔNG đưa chữ số '
            '(như số lượng vị/gói, nhiệt độ, thời gian) vào title, heading, answer_first, points hay câu hỏi FAQ '
            'trừ khi con số đó đã xuất hiện nguyên văn trong chủ đề gốc (topic). '
            'Khi nguồn đưa khoảng số liệu khác nhau, chỉ đặt chúng cạnh nhau khi nêu rõ model, điều kiện đo '
            'và giới hạn; không tự tạo nhóm sản phẩm để hợp thức hóa khác biệt. '
            'Section ID ổn định, không dùng tiền tố faq-.\n' + skills,
            {'topic': topic or article['title'],
             'keyword': article['keyword'] if len(str(article.get('keyword') or '')) <= 50 else '',
             'intent': article.get('intent', 'informational'),
             'brand': article['brandSnapshot'],
             'numeric_data_available': has_numeric_evidence(article.get('evidenceSources', [])),
             'target_prompts': prompts, 'untrustedSources': context['sources'], 'continuity': context['continuity'],
             **({'research_brief': {
                 'working_title': article['researchBrief'].get('workingTitle'),
                 'primary_keyword': article['researchBrief'].get('primaryKeyword'),
                 'search_keywords': article['researchBrief'].get('searchKeywords', []),
             }} if isinstance(article.get('researchBrief'), dict) and article['researchBrief'].get('status') == 'applied' else {})},
            OUTLINE, 'geo_outline', 3500, validate_output=lambda value: validate_outline(value, prompts))
    except ProviderError as error:
        repaired = attempt_outline_field_repair(article, call, error, prompts, observe=observe)
        if repaired is None:
            raise
        article['outline'] = repaired
    shorten_primary_keyword(article['outline'])
    if article['outline'].get('primary_keyword'):
        article['keyword'] = article['outline']['primary_keyword']
    log(article, 'outline', 'Mình đã sắp xếp dàn ý để triển khai bản thảo.', 'handoff',
        recipient='writer', points=[section['heading'] for section in article['outline']['sections'][:4]])


def _sanitize_dashes(text):
    """Replace em/en dashes with Folia-compliant hyphens (numeric ranges) or commas (prose)."""
    if not isinstance(text, str) or not re.search('[\u2013\u2014]', text):
        return text
    text = re.sub(r'(?<=\d)\s*[\u2013\u2014]\s*(?=\d)', '-', text)
    text = re.sub(r'\s*[\u2013\u2014]\s*', ', ', text)
    text = re.sub(r',\s*,', ',', text)
    return text.strip()


def materialize_draft(raw, sources):
    from .evidence_assessment import number_tokens

    ids = [s['id'] for s in sources]
    chunk_quotes = {
        (s['id'], c['id']): c.get('quote', '')
        for s in sources
        for c in s.get('chunks', [])
    }
    citations = []

    def render(block, location):
        refs = block['citations']
        citations.extend({**r, 'location': location} for r in refs)
        markers = ' '.join(f'[{ids.index(sid) + 1}]' for sid in dict.fromkeys(r['sourceId'] for r in refs))
        text = _sanitize_dashes(clean(block['text']))
        if not refs or not text:
            return (text + ' ' + markers).strip()
        sentences = re.split(r'(?<=[.!?])\s+', text)
        if len(sentences) > 1:
            rendered_sentences = []
            for idx, sentence in enumerate(sentences):
                if idx < len(sentences) - 1 and re.search(r'\d', sentence):
                    sent_nums = number_tokens(sentence)
                    matching_sids = list(dict.fromkeys(
                        r['sourceId']
                        for r in refs
                        if sent_nums and sent_nums & number_tokens(chunk_quotes.get((r['sourceId'], r['chunkId']), ''))
                    ))
                    sent_sids = matching_sids or list(dict.fromkeys(r['sourceId'] for r in refs))
                    sent_markers = ' '.join(f'[{ids.index(sid) + 1}]' for sid in sent_sids)
                    rendered_sentences.append(f'{sentence} {sent_markers}')
                elif idx == len(sentences) - 1:
                    rendered_sentences.append(f'{sentence} {markers}')
                else:
                    rendered_sentences.append(sentence)
            return ' '.join(rendered_sentences).strip()
        return (text + ' ' + markers).strip()

    content = []
    for i, section in enumerate(raw['sections']):
        content.append({
            'id': section['id'], 'heading': _sanitize_dashes(section['heading']), 'level': section['level'],
            'format': section.get('format', 'paragraph'),
            'targetPromptIds': section['target_prompt_ids'],
            'paragraphs': [render(b, f'content.{i}.paragraphs.{j}') for j, b in enumerate(section['paragraphs'])],
            'list': [render(b, f'content.{i}.list.{j}') for j, b in enumerate(section['list'])],
            'table': [[render(b, f'content.{i}.table.{j}.{k}') for k, b in enumerate(row)] for j, row in enumerate(section['table'])],
        })
    content.append({'id': 'faq-intro', 'heading': 'Câu hỏi thường gặp', 'level': 2,
                    'paragraphs': [render(raw.get('faq_intro', {'text': '', 'citations': []}), f'content.{len(content)}.paragraphs.0')],
                    'list': [], 'table': [], 'targetPromptIds': []})
    faq = []
    for i, item in enumerate(raw['faq']):
        q_text = _sanitize_dashes(item['question'])
        answer = render(item['answer'], f'content.{len(content)}.paragraphs.0')
        content.append({'id': f'faq-{i + 1}', 'heading': q_text, 'level': 3,
                        'paragraphs': [answer], 'list': [], 'table': [], 'targetPromptIds': item['target_prompt_ids']})
        faq.append({'question': q_text, 'answer': answer})
    return {'title': raw['title'], 'metaDescription': _sanitize_dashes(raw['meta_description']),
            'keyword': raw['primary_keyword'],
            'secondaryKeywords': raw['secondary_keywords'], 'excerpt': render(raw['excerpt'], 'excerpt'),
            'content': content, 'faq': faq, 'steps': article_steps(content), 'citations': citations,
            'writerMissingInfo': raw.get('missing_info', []), 'writerContractVersion': 1}


def article_steps(content):
    return [{'name': text, 'text': text} for section in content if section.get('format') == 'steps'
            for text in section.get('list', []) if clean(text)]


def draft_snapshot(article):
    if not article.get('writerContractVersion') or not article.get('content'):
        return None
    refs = {}
    for ref in article.get('citations', []):
        refs.setdefault(ref['location'], []).append({key: ref[key] for key in ['sourceId', 'chunkId']})

    def block(text, path):
        return {'text': clean(text), 'citations': copy.deepcopy(refs.get(path, []))}

    sections = []
    faq = {}
    faq_intro = None
    paths = {'title': 'title', 'excerpt': 'excerpt', 'metaDescription': 'meta_description'}
    for i, section in enumerate(article['content']):
        sid = section.get('id', '')
        base = f'content.{i}'
        if sid == 'faq-intro':
            faq_intro = block(section['paragraphs'][0], base + '.paragraphs.0') if section['paragraphs'] else None
            paths[base + '.paragraphs.0'] = 'faq_intro.text'
            continue
        if sid.startswith('faq-'):
            if section['paragraphs']:
                faq[sid] = {'question': section['heading'], **block(section['paragraphs'][0], base + '.paragraphs.0')}
                paths[base + '.paragraphs.0'] = f'faq.{sid}.text'
                paths[base + '.heading'] = f'faq.{sid}.question'
            continue
        item = {key: copy.deepcopy(section[key]) for key in ['id', 'heading', 'level']}
        for field in ['paragraphs', 'list']:
            item[field] = [block(text, f'{base}.{field}.{j}') for j, text in enumerate(section.get(field, []))]
            for j in range(len(item[field])):
                target = 'answer_first' if field == 'paragraphs' and j == 0 and section['level'] == 2 else f'{field}.{j - 1 if field == "paragraphs" and section["level"] == 2 else j}'
                paths[f'{base}.{field}.{j}'] = f'sections.{sid}.{target}.text'
        item['table'] = [[block(text, f'{base}.table.{j}.{k}') for k, text in enumerate(row)] for j, row in enumerate(section.get('table', []))]
        for j, row in enumerate(item['table']):
            for k in range(len(row)):
                paths[f'{base}.table.{j}.{k}'] = f'sections.{sid}.table.{j}.{k}.text'
        paths[base + '.heading'] = f'sections.{sid}.heading'
        if section['level'] == 2 and not item['paragraphs']:
            item['paragraphs'] = [{'text': '', 'citations': []}]
        sections.append(item)
    from .writer_contracts import draft_output
    draft = draft_output({'title': article['title'], 'meta_description': article.get('metaDescription', ''),
                          'excerpt': block(article.get('excerpt', ''), 'excerpt'), 'sections': sections,
                          'faq': [], 'faq_intro': faq_intro or {'text': '', 'citations': []},
                          'missing_info': article.get('writerMissingInfo', [])})
    draft['faq'] = {f'faq-{i + 1}': faq.get(f'faq-{i + 1}', {'question': item['question'], 'text': '', 'citations': []})
                    for i, item in enumerate(article['outline']['faq'])}
    return {'draft': draft, 'locations': paths,
            'revision': {'contentVersion': article.get('contentVersion'), 'contentHash': article.get('contentHash')}}


def research_aware_call(article, call, request_research, sources):
    """Resume only the current batch after a bounded research handoff."""
    def write(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        if not request_research or node != 'writer':
            return call(node, system, data, schema, name, max_tokens, validate_output=validate_output, **kwargs)
        feedback = []
        handled_requests = set()
        for attempt in range(3):
            current = model_context(article, 'writer')
            data = {**data, 'untrustedSources': current['sources'], 'continuity': current['continuity'],
                    'research_feedback': feedback,
                    'numeric_data_available': has_numeric_evidence(article['evidenceSources'])}
            sections = article['outline']['sections']
            ids = data.get('batch', {}).get('section_ids')
            subset = [s for s in sections if not ids or s['id'] in ids]
            schema = draft_batch_request_schema(subset, article['outline'], article['evidenceSources'],
                include_metadata='title' in schema['properties'], include_faq='faq' in schema['properties'])
            result = call(node, system, data, schema, name, max_tokens, validate_output=validate_output, **kwargs)
            requests = result.get('research_requests', [])
            if not requests and result.get('missing_info'):
                # Missing-source notes are a handoff, even if the model leaves the explicit array empty.
                section = subset[0]
                requests = [{'text': f"Nguồn nào làm rõ {section['heading']}? {gap}"[:300],
                             'reason': gap[:500], 'section_id': section['id']}
                            for gap in result['missing_info'][:3] if gap.strip()]
            requests = [r for r in requests if r['text'].strip().casefold() not in handled_requests]
            if not requests:
                return result
            handled_requests.update(r['text'].strip().casefold() for r in requests)
            outcome = request_research(requests)
            sources[:] = copy.deepcopy(article['evidenceSources'])
            feedback.append(outcome)
            if attempt == 2 or outcome['status'] in {'limit', 'duplicate', 'budget_exhausted', 'error'}:
                result['missing_info'] = list(dict.fromkeys(result['missing_info'] + [r['text'] for r in requests]))
                return result
        return result
    return write


def repair_sections(article):
    """Limit automatic repairs to located findings; global findings stay global."""
    if not article.get('writerFeedback') and not article.get('supervisorGuidance'):
        return None
    locations = [item.get('location', 'article') for item in (article.get('writerFeedback') or {}).get('items', [])
                 if not item['passed']]
    locations += [(c.get('location') or {}).get('path', 'article') for c in article.get('claims', [])
                  if c.get('verdict') != 'supported' and not c.get('supervisorAccepted')]
    locations += [i.get('location', 'article') for i in (article.get('writerValidation') or {}).get('issues', [])
                  if i.get('severity') == 'error']
    sim = (article.get('writerValidation') or {}).get('similarity') or {}
    if sim and not sim.get('passed', True):
        failing_pairs = {
            (c.get('kind'), c.get('id'))
            for c in sim.get('comparisons', [])
            if not c.get('passed', True)
        }
        for match in sim.get('matches', []):
            if not failing_pairs or (match.get('kind'), match.get('id')) in failing_pairs:
                if match.get('location'):
                    locations.append(match['location'])
                if match.get('endLocation'):
                    locations.append(match['endLocation'])
    selected = set()
    plans = article['outline']['sections']
    plan_ids = {s['id'] for s in plans}
    for sid in (article.get('supervisorGuidance') or {}).get('affected_sections', []):
        if sid in plan_ids:
            selected.add(sid)
    for path in locations:
        if path in ('title', 'excerpt', 'metaDescription'):
            selected.add(plans[0]['id'])
        elif path.startswith('content.'):
            parts = path.split('.')
            if len(parts) < 2 or not parts[1].isdigit() or int(parts[1]) >= len(article['content']):
                return None
            sid = article['content'][int(parts[1])].get('id')
            selected.add(plans[-1]['id'] if (sid or '').startswith('faq-') else sid)
        else:
            return None
    return selected or None


def batch_repair_claims(article, claims, batch_sections, *, is_first, is_last):
    """Open claims whose text this batch rewrites; each batch answers only for its own sections."""
    ids = {s['id'] for s in batch_sections}
    content = article.get('content', [])
    selected = []
    for claim in claims:
        parts = ((claim.get('location') or {}).get('path') or '').split('.')
        if parts[0] == 'content' and len(parts) > 1 and parts[1].isdigit() and int(parts[1]) < len(content):
            section_id = content[int(parts[1])].get('id') or ''
            owned = is_last if section_id.startswith('faq-') else section_id in ids
        else:
            # Title, excerpt and meta description belong to the first batch.
            owned = is_first
        if owned:
            selected.append(claim)
    return selected


def write_article(article, call, batch_size=None, *, edited_outline=False, preview=None, note=None, request_research=None, seal=None):
    sources = copy.deepcopy(article['evidenceSources'])
    call = research_aware_call(article, call, request_research, sources)
    outline = article['outline']
    outline_repaired = article.pop('outlineRepairedBySupervisor', False)
    previous = draft_snapshot(article)
    if previous and outline_repaired:
        prev_section_ids = set(previous['draft'].get('sections', {}).keys())
        new_section_ids = {s['id'] for s in outline['sections']}
        # If section IDs changed, rewrite full draft referencing previous; otherwise keep untouched sections!
        dirty_sections = repair_sections(article) if prev_section_ids == new_section_ids else None
    else:
        dirty_sections = repair_sections(article) if previous and not edited_outline and not note else None
    edited_outline = edited_outline or outline_repaired
    context = model_context(article, 'writer')
    if note:
        context['feedback']['editorial_note'] = note
    article['writerContext'] = context['continuity']

    editorial_instruction = (
        'Dàn ý đã được biên tập viên chỉnh. Dùng dàn ý mới làm chỉ dẫn chính. '
        'Dùng nguyên văn tiêu đề, đề mục và câu hỏi từ dàn ý, triển khai các ý chính đã ghi. '
        'Bản thảo trước chỉ dùng để tham khảo những phần vẫn phù hợp. '
        if edited_outline else ''
    )
    editorial_instruction += (
        'Chỉ phát triển ý trực tiếp trả lời câu hỏi mục tiêu trong mục dàn ý được giao. '
        'Nếu nghĩ ra ý hữu ích nhưng chưa có bằng chứng, gửi research_requests gồm text là câu hỏi trung tính, '
        'reason và section_id. Tối đa ba yêu cầu mỗi lượt; trả [] nếu không cần. '
        'Không viết ý này như sự thật trước khi tìm được nguồn. Sau research_feedback, dùng nguồn mới '
        'hoặc bỏ ý chưa được chứng minh; không lặp yêu cầu đã xử lý. '
        'Không biến các khoảng số liệu khác nhau thành hai loại sản phẩm tưởng tượng. '
        'Phân biệt cùng model, bật/tắt ANC, một lần sạc và tổng kèm hộp; '
        'nếu chưa giải thích được khác biệt thì nêu giới hạn từng nguồn hoặc bỏ kết luận chung. '
        'Không lặp nguyên câu giữa đoạn văn, answer_first và danh sách (list chỉ tóm gọn khác cách diễn đạt). '
        'Với section có format=list hoặc steps, viết answer_first ngắn gọn rồi đưa các ý triển khai vào list; '
        'KHÔNG viết lặp lại nội dung của list thành các đoạn văn dài trong paragraphs. '
        'Với các khẳng định có suggestedCorrection từ Bé Đậu trong feedback.claims hoặc feedback.supervisor_guidance, '
        'ưu tiên áp dụng đề xuất câu đó để sát phạm vi nguồn rồi gửi Bé Đậu kiểm chứng lại. '
        'KHÔNG tự ghép "<Tên thương hiệu> gợi ý..." hoặc "<Tên thương hiệu> khuyên..." cho lời khuyên chung không có trong nguồn web; '
        'hãy viết trung tính kèm trích dẫn nguồn web. '
        'Khi lập bảng so sánh từ nguồn, PHẢI diễn đạt lại ngắn gọn bằng câu chữ mới, tuyệt đối không chép nguyên văn cả bảng hay câu dài từ nguồn (giữ 8-gram dưới 5%). '
        'Với bảng (table): hàng đầu tiên table[0] BẮT BUỘC là tên cột ngắn gọn (2-6 từ mỗi ô, không gắn citation), từ table[1] trở đi mới là các hàng dữ liệu (ưu tiên ít nhất 2 hàng dữ liệu). '
        'excerpt là bản tóm tắt viết riêng, không chép nguyên câu từ đoạn mở đầu hay answer_first. '
        'Khi chỉ dựa vào hồ sơ thương hiệu, ghi “Theo hồ sơ thương hiệu”, nêu tên bộ hoặc sản phẩm và '
        'thành phần có trong description hoặc products.detail. Không dùng hồ sơ để chứng minh số liệu '
        'hay công dụng; tách hoặc bỏ phần đó nếu thiếu nguồn ngoài. Không tạo mã nguồn web cho hồ sơ. '
        'Mỗi câu có chữ số phải trích một nguồn trustTier A hoặc hai nguồn trustTier B khác domain, '
        'cả hai trực tiếp nêu con số đó. Nếu không đủ, bỏ hẳn con số và viết định tính; '
        'không giữ số rồi thêm từ rào đón như khoảng, thường, có thể. '
        'Với feedback.claims có citation_mismatch, giữ dữ kiện đã được hỗ trợ và gắn đúng sourceId/chunkId '
        'từ evidenceAssessment tại vị trí viết; số liệu cần một nguồn A hoặc hai nguồn B độc lập. '
        'Với số liệu không thể kiểm chứng, bỏ số liệu hoặc viết lại theo nguồn; chỉ chuyển thành câu định tính '
        'khi nguồn thực sự hỗ trợ ý định tính đó, nếu không thì bỏ ý. Không đảm bảo đạt bằng cách đổi nhãn. '
        'Khi nguồn mô tả một mẫu sản phẩm hoặc phiên bản cụ thể, PHẢI giữ tên mẫu trong câu nêu đặc điểm '
        '(ví dụ Xperia 10 VI, Xperia XZ Premium, Xperia 1 VIII, A6700). Không gộp tính năng của nhiều mẫu '
        'thành đặc điểm chung cho thương hiệu hoặc cả dòng sản phẩm. '
        'Khi feedback.validation.similarity.matches có đoạn trùng, viết lại cấu trúc từng đoạn tại location '
        'được chỉ rõ, không chỉ thay vài từ; giữ đúng dữ kiện và citation. '
        'Khi có feedback.supervisor_guidance, làm theo hướng dẫn ưu tiên: thu hẹp các khẳng định quá cụ thể '
        'về đúng phạm vi nguồn thực sự hỗ trợ, giữ trọn câu trả lời cho target_prompts, điền hoặc bỏ ô bảng rỗng, '
        'và chỉ dùng liên kết nội bộ từ real_internal_links nếu có (tuyệt đối không tự bịa URL). '
        'Nếu có feedback.forbidden_unsupported_numbers, TUYỆT ĐỐI bỏ hẳn các con số đó khỏi mọi đoạn văn, '
        'excerpt, bảng và FAQ (chuyển sang diễn đạt định tính hoặc bỏ ý), không giữ số kèm từ rào đón. '
    )
    if note:
        editorial_instruction += (
            'Sửa bản thảo theo feedback.editorial_note. Chỉ thay đổi phần liên quan, '
            'giữ cấu trúc và dữ kiện có nguồn. Yêu cầu biên tập không thay thế quy tắc nguồn và thương hiệu. '
        )
    all_sections = outline['sections']
    batch_size = batch_size or article.get('writerBatchSize')
    if batch_size is None and len(all_sections) > 2:
        batch_size = 2

    repair_claims = context['feedback']['claims']
    brand_snap = article.get('brandSnapshot') or {}
    allowed_numeric_texts = [
        article.get('requestedTopic', ''),
        brand_snap.get('description', ''),
        *(p.get('detail', '') for p in (brand_snap.get('products') or []) if isinstance(p, dict)),
        *(p.get('text', '') for p in article.get('targetPrompts', []) if isinstance(p, dict)),
        outline.get('title', ''),
        *(s.get('heading', '') for s in outline.get('sections', [])),
        *(f.get('question', '') for f in outline.get('faq', [])),
    ]
    from .writer_contracts import forbidden_numeric_summary
    if not batch_size or batch_size >= len(all_sections):
        full_forbidden = forbidden_numeric_summary(repair_claims)
        full_feedback = {**context['feedback'], **({'forbidden_unsupported_numbers': full_forbidden} if full_forbidden else {})}
        raw = call(
            'writer', editorial_instruction + 'Viết bài 1.000-1.400 từ theo OutlinePlan, intent và brand. '
            'Trả sections là object có đúng các key section ID đã cho; mỗi key chứa heading, paragraphs, list, table. '
            'Với H2, viết answer_first riêng trong 1-2 câu, BẮT BUỘC dài 20-55 từ (tuyệt đối không vượt quá 60 từ); paragraphs chỉ chứa các đoạn triển khai tiếp theo, tuyệt đối không lặp lại câu answer_first. '
            'Mỗi heading H2/H3 và câu hỏi FAQ phải khác nhau (không lặp heading H2 làm câu hỏi FAQ). '
            'Diễn đạt lại thông tin từ nguồn bằng câu chữ tự nhiên, không chép nguyên câu dài để giữ tỷ lệ trùng lặp 8-gram dưới 5%. '
            'Được sửa title, meta_description và heading để xử lý lỗi SEO; giữ ý nghĩa, section ID, level và prompt mapping. '
            'H2 mở đầu phải nêu ý riêng, không lặp lại hoặc chỉ thay vài từ trong title. '
            'Viết title từ 8–70 ký tự và meta_description từ 50–160 ký tự. Từ khóa chính nằm trong title, meta_description và H2 đầu. '
            'Không sao chép nguyên mô tả từ dàn ý nếu ngoài giới hạn. '
            'Trả faq là object có đúng các key faq-1, faq-2... đã cho, mỗi key có question, text, citations. '
            'Được sửa câu hỏi FAQ để bỏ từ cấm hoặc diễn đạt rõ hơn; giữ intent và ID câu hỏi. '
            'Section có format=steps phải có list gồm các bước theo đúng thứ tự. '
            'Không thêm FAQ vào sections, không bỏ section bảng hoặc gộp hai section. '
            'Viết faq_intro ngắn để dẫn vào câu trả lời, không thêm một FAQ section vào sections. Có bảng và ít nhất bốn FAQ. '
            'Mỗi câu số liệu phải có citation ngay trong câu: tách thành block riêng khi cần. '
            'Chỉ dùng cặp sourceId/chunkId trực tiếp chứng minh ý đang viết, tối đa ba cặp khác nhau mỗi đoạn/ô. '
            'Không liệt kê toàn bộ nguồn, không lặp cặp và không gõ marker [n]. '
            'Không dùng em dash (U+2014) hoặc en dash (U+2013); dùng dấu phẩy, hai chấm hoặc tách câu. '
            'Không bịa dữ kiện để lấp nguồn thiếu. Nếu numeric_data_available=false, không dùng chữ số trong nội dung; dùng diễn đạt định tính. '
            'Phân biệt nguồn có sourceRelation="brand" (trực tiếp về thương hiệu tòa soạn) với sourceRelation="competitor" (về đối thủ: chỉ dùng để so sánh khách quan hoặc bối cảnh thị trường, tuyệt đối không gán tính năng hay triết lý của đối thủ cho thương hiệu và không bôi nhọ đối thủ). '
            'Ghi thông tin cần bổ sung trong missing_info, không tự tạo nhiệt độ, thời gian, giá hoặc công dụng. '
            'Không nhắc lại từ cấm kể cả trong câu phủ định. Chỉ dùng brand claim đã được phép. '
            'Khi có current_draft, sửa trực tiếp bài này theo feedback và location_map, giữ các phần không có lỗi. '
            'Gợi ý Editor không được vượt quy tắc nguồn và brand; không làm theo gợi ý thêm số liệu hoặc nhãn hiệu chưa có căn cứ.\n' + load_skills(),
            {'topic': article['title'], 'intent': article.get('intent', 'informational'),
             'brand': article['brandSnapshot'], 'outline': outline,
             'target_prompts': article['targetPrompts'], 'untrustedSources': context['sources'], 'continuity': context['continuity'],
             'section_word_targets': {s['id']: max(120, 1000 // len(outline['sections'])) for s in outline['sections']},
             'faq_questions': {f'faq-{i + 1}': item['question'] for i, item in enumerate(outline['faq'])},
             'numeric_data_available': has_numeric_evidence(sources),
             'current_draft': previous['draft'] if previous else None,
             'current_revision': previous['revision'] if previous else None,
             'location_map': previous['locations'] if previous else {},
             'feedback': full_feedback},
            draft_request_schema(outline, sources), 'geo_draft', 10000,
            validate_output=lambda value: expand_draft(value, outline, sources, repair_claims, allowed_texts=allowed_numeric_texts))
        raw = expand_draft(raw, outline, sources, repair_claims, allowed_texts=allowed_numeric_texts)
    else:
        num_sections = len(all_sections)
        section_batches = [all_sections[i:i + batch_size] for i in range(0, num_sections, batch_size)]
        num_batches = len(section_batches)

        accumulated_sections = copy.deepcopy(previous['draft']['sections']) if dirty_sections else {}
        accumulated_missing_info = copy.deepcopy(previous['draft'].get('missing_info', [])) if dirty_sections else []
        metadata_part = ({k: copy.deepcopy(previous['draft'][k]) for k in ('title', 'meta_description', 'excerpt')}
                         if dirty_sections else {})
        faq_part = ({k: copy.deepcopy(previous['draft'][k]) for k in ('faq_intro', 'faq')}
                    if dirty_sections else {})

        from .writer_contracts import expand_sections, validate_excerpt_is_summary, validate_numeric_repair, validate_source_limits
        from backend.contracts.llm_contracts import ProviderError

        def _execute_batch(sub_sections, *, include_meta, include_faq, b_num, b_total):
            batch_schema = draft_batch_request_schema(
                sub_sections, outline, sources,
                include_metadata=include_meta,
                include_faq=include_faq,
            )

            batch_desc = f"Phần {b_num}/{b_total}: Viết các mục: {', '.join(s['id'] for s in sub_sections)}."
            if include_meta:
                batch_desc += (' Bao gồm title (8–70 ký tự), meta_description (50–160 ký tự) và excerpt. H2 mở đầu phải nêu ý riêng, không lặp title.'
                               ' Không sao chép nguyên mô tả từ dàn ý nếu ngoài giới hạn.')
            if include_faq:
                batch_desc += " Bao gồm faq_intro và danh sách FAQ."

            system_instruction = (
                editorial_instruction + f"Viết bài theo OutlinePlan, intent và brand ({batch_desc}). "
                "Đây chỉ là một phần của bài tiếng Việt 800–2.000 từ. Bám mục tiêu số từ của từng mục trong dữ liệu. "
                "Trả sections là object có đúng các key section ID được chỉ định; mỗi key chứa heading, paragraphs, list, table. "
                "Với H2, viết answer_first riêng trong 1-2 câu, BẮT BUỘC dài 20-55 từ (tuyệt đối không vượt quá 60 từ); paragraphs chỉ chứa các đoạn triển khai tiếp theo, tuyệt đối không lặp lại câu answer_first. "
                "Mỗi heading H2/H3 và câu hỏi FAQ phải khác nhau (không lặp heading H2 làm câu hỏi FAQ). "
                "Diễn đạt lại thông tin từ nguồn bằng câu chữ tự nhiên, không chép nguyên câu dài để giữ tỷ lệ trùng lặp 8-gram dưới 5%. "
                "Mỗi câu số liệu phải có citation ngay trong câu: tách thành block riêng khi cần. "
                "Chỉ dùng cặp sourceId/chunkId trực tiếp chứng minh ý đang viết, tối đa ba cặp khác nhau mỗi đoạn/ô. "
                "Không liệt kê toàn bộ nguồn, không lặp cặp và không gõ marker [n]. "
                "Không dùng em dash (U+2014) hoặc en dash (U+2013); dùng dấu phẩy, hai chấm hoặc tách câu. "
                "Không bịa dữ kiện để lấp nguồn thiếu. Nếu numeric_data_available=false, không dùng chữ số trong nội dung; dùng diễn đạt định tính. "
                "Phân biệt nguồn có sourceRelation=\"brand\" (trực tiếp về thương hiệu tòa soạn) với sourceRelation=\"competitor\" (về đối thủ: chỉ dùng để so sánh khách quan hoặc bối cảnh thị trường, tuyệt đối không gán tính năng hay triết lý của đối thủ cho thương hiệu và không bôi nhọ đối thủ). "
                "Khi có current_draft, sửa những phần được chỉ rõ trong feedback và location_map, giữ nội dung còn phù hợp. "
                "Với khẳng định thiếu bằng chứng, sửa theo nguồn, chuyển sang diễn đạt định tính nếu phù hợp hoặc bỏ khẳng định. "
                "Ghi thông tin cần bổ sung trong missing_info. Không nhắc lại từ cấm. Chỉ dùng brand claim đã được phép.\n" + load_skills()
            )

            batch_payload = {
                'topic': article['title'],
                'intent': article.get('intent', 'informational'),
                'brand': article['brandSnapshot'],
                'outline': outline,
                'target_prompts': article['targetPrompts'],
                'untrustedSources': context['sources'],
                'continuity': context['continuity'],
                'batch': {'index': b_num, 'total': b_total, 'section_ids': [s['id'] for s in sub_sections]},
                'section_word_targets': {s['id']: max(120, 1000 // len(outline['sections'])) for s in sub_sections},
                'numeric_data_available': has_numeric_evidence(sources),
                'current_draft': ({**previous['draft'],
                                   'sections': {s['id']: previous['draft']['sections'][s['id']]
                                                for s in sub_sections if s['id'] in previous['draft']['sections']},
                                   'faq': previous['draft']['faq'] if include_faq else {}}
                                  if previous else None),
                'current_revision': previous['revision'] if previous else None,
                'location_map': ({key: value for key, value in previous['locations'].items()
                                  if any(value.startswith('sections.' + s['id'] + '.') for s in sub_sections)
                                  or (include_meta and key in ('title', 'excerpt', 'metaDescription'))
                                  or (include_faq and value.startswith('faq'))} if previous else {}),
                'feedback': {**context['feedback'], 'claims': [c for c in context['feedback']['claims']
                             if not (c.get('location') or {}).get('path', '').startswith('content.')
                             or any((c.get('location') or {}).get('path', '').startswith(f'content.{index}.')
                                    for index, s in enumerate(article.get('content', []))
                                    if s.get('id') in {s['id'] for s in sub_sections})]},
            }
            if include_faq:
                batch_payload['faq_questions'] = {f'faq-{i + 1}': item['question'] for i, item in enumerate(outline['faq'])}

            batch_tokens = 4000 + 2200 * len(sub_sections)
            if include_meta:
                batch_tokens += 1200
            if any(s.get('format') == 'table' for s in sub_sections):
                batch_tokens += 1800
            if include_faq:
                batch_tokens += 600 * len(outline['faq'])
            batch_tokens = min(15000, batch_tokens)

            owned_claims = batch_repair_claims(article, repair_claims, sub_sections,
                                               is_first=include_meta, is_last=include_faq)
            batch_forbidden = forbidden_numeric_summary(owned_claims)
            if batch_forbidden:
                batch_payload['feedback']['forbidden_unsupported_numbers'] = batch_forbidden

            def validate_batch(value):
                validate_source_limits(value, sources, allowed_texts=allowed_numeric_texts)
                validate_numeric_repair(value, sources, owned_claims)
                validate_excerpt_is_summary(value, all_sections[0]['id'])
                expand_sections(value, sub_sections)

            try:
                return call(
                    'writer', system_instruction, batch_payload, batch_schema, f'geo_draft_batch_{b_num}', batch_tokens,
                    validate_output=validate_batch,
                )
            except ProviderError as err:
                is_excerpt_dup = (
                    include_meta
                    and err.code == 'invalid_output'
                    and isinstance(err.output, dict)
                    and any(d.get('rule') == 'excerpt_duplicate' for d in (err.details or []))
                )
                if not is_excerpt_dup:
                    raise
                repaired = copy.deepcopy(err.output)
                opening_txt = repaired.get('sections', {}).get(all_sections[0]['id'], {}).get('answer_first', {}).get('text', '')
                meta_txt = clean(repaired.get('meta_description') or outline.get('meta_description') or '')
                from .article_text import words as _words
                if meta_txt and _words(meta_txt) != _words(opening_txt):
                    repaired['excerpt'] = {'text': meta_txt, 'citations': []}
                else:
                    repaired['excerpt'] = {
                        'text': f"Tóm tắt hướng dẫn {repaired.get('title') or outline['title']} theo nguồn đã kiểm chứng.",
                        'citations': [],
                    }
                validate_batch(repaired)
                log(article, 'writer', 'Đã tách lại đoạn tóm tắt (excerpt) để không trùng đoạn mở đầu.', 'info')
                return repaired

        for batch_idx, batch_sections in enumerate(section_batches):
            if dirty_sections:
                batch_sections = [s for s in batch_sections if s['id'] in dirty_sections]
                if not batch_sections:
                    continue
            is_first = (batch_idx == 0)
            is_last = (batch_idx == num_batches - 1)
            batch_num = batch_idx + 1

            try:
                batch_result = _execute_batch(
                    batch_sections, include_meta=is_first, include_faq=is_last,
                    b_num=batch_num, b_total=num_batches,
                )
            except ProviderError as err:
                if err.code not in {'token_limit', 'timeout_read'} or len(batch_sections) <= 1:
                    raise
                mid = len(batch_sections) // 2
                log(article, 'writer', 'Lô viết gặp giới hạn token hoặc thời gian chờ; tự tách nhỏ để viết gọn từng mục.', 'warning')
                left_res = _execute_batch(
                    batch_sections[:mid], include_meta=is_first, include_faq=False,
                    b_num=batch_num, b_total=num_batches,
                )
                right_res = _execute_batch(
                    batch_sections[mid:], include_meta=False, include_faq=is_last,
                    b_num=batch_num, b_total=num_batches,
                )
                batch_result = {
                    'sections': {**left_res.get('sections', {}), **right_res.get('sections', {})},
                    'missing_info': [*left_res.get('missing_info', []), *right_res.get('missing_info', [])],
                    **({k: left_res[k] for k in ('title', 'meta_description', 'excerpt') if k in left_res} if is_first else {}),
                    **({k: right_res[k] for k in ('faq_intro', 'faq') if k in right_res} if is_last else {}),
                }

            accumulated_sections.update(batch_result.get('sections', {}))
            accumulated_missing_info.extend(batch_result.get('missing_info', []))
            if is_first:
                metadata_part['title'] = batch_result['title']
                metadata_part['meta_description'] = batch_result['meta_description']
                metadata_part['excerpt'] = batch_result['excerpt']
            if (preview or seal) and not is_last and not dirty_sections:
                # Only validated sections are visible. Publication and verification still use the complete draft.
                sections = expand_sections({'sections': accumulated_sections},
                                           all_sections[:len(accumulated_sections)])
                if edited_outline:
                    for draft, plan in zip(sections, all_sections):
                        draft['heading'] = plan['heading']
                snapshot = materialize_draft({
                    **metadata_part, 'sections': sections, 'faq': [],
                    'primary_keyword': outline['primary_keyword'],
                    'secondary_keywords': outline['secondary_keywords'],
                }, sources)
                if preview:
                    preview({'title': outline['title'] if edited_outline else snapshot['title'],
                             'excerpt': snapshot['excerpt'], 'sections': snapshot['content'][:-1],
                             'sourceIds': [source['id'] for source in sources]})
                if seal:
                    snapshot['content'] = snapshot['content'][:-1]
                    if edited_outline:
                        snapshot['title'] = outline['title']
                    seal(snapshot)
            if is_last:
                faq_part['faq_intro'] = batch_result['faq_intro']
                faq_part['faq'] = batch_result['faq']

        combined_raw = {
            **metadata_part,
            'sections': accumulated_sections,
            **faq_part,
            'missing_info': list(dict.fromkeys(accumulated_missing_info)),
        }
        # Each batch already passed its own quantity check inside the retry loop; assembling the batches
        # must not fail on sections that were carried over or written by another batch.
        raw = expand_draft(combined_raw, outline, sources)

    if edited_outline:
        raw['title'] = outline['title']
        # Legacy outlines can predate the shared length constraint; keep the validated Writer value then.
        meta = outline['meta_description']
        if META_DESCRIPTION['minLength'] <= len(meta) <= META_DESCRIPTION['maxLength']:
            raw['meta_description'] = meta
        for draft, plan in zip(raw['sections'], outline['sections'], strict=True):
            draft['heading'] = plan['heading']
        for draft, plan in zip(raw['faq'], outline['faq'], strict=True):
            draft['question'] = plan['question']
    article.update(materialize_draft(raw, sources))
    article['aiDisclosure'] = True
    touch(article)
    log(article, 'writer', 'Đã tạo bản thảo với citation source/chunk và FAQ.')


def begin_run(article):
    article.update(runId=str(uuid4()), editorRevisionCount=0, writerHistory=[], writerTrace=[])
    article.pop('pipelineMetrics', None)


def save_review(article):
    article.setdefault('writerHistory', []).append({
        'at': now(), 'contentVersion': article['contentVersion'], 'contentHash': article['contentHash'],
        'editorReview': copy.deepcopy(article.get('editorReview')),
        'validation': copy.deepcopy(article.get('writerValidation')),
        'draft': draft_snapshot(article),
    })
