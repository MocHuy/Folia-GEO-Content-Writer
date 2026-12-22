import copy
import re

from .article_text import words
from .schemas import STR, STRINGS, obj
from backend.contracts.llm_contracts import ProviderError, validate


PROMPT = obj({'id': STR, 'text': STR})
FORMAT = {'type': 'string', 'enum': ['paragraph', 'list', 'steps', 'table']}
REF = obj({'sourceId': STR, 'chunkId': STR})
META_DESCRIPTION = {'type': 'string', 'minLength': 50, 'maxLength': 160}
META_DESCRIPTION_REPAIR = obj({'meta_description': META_DESCRIPTION})
SECTION = {
    'id': STR, 'heading': STR, 'level': {'type': 'integer', 'enum': [2, 3]},
    'answer_first': STR, 'points': STRINGS, 'format': FORMAT,
    'needs_citation': {'type': 'boolean'}, 'target_prompt_ids': STRINGS,
}
OUTLINE = obj({
    'title': STR, 'meta_description': META_DESCRIPTION, 'primary_keyword': STR,
    'secondary_keywords': STRINGS,
    'target_prompts': {'type': 'array', 'minItems': 1, 'maxItems': 100, 'items': PROMPT},
    'sections': {'type': 'array', 'minItems': 1, 'maxItems': 20, 'items': obj(SECTION)},
    'faq': {'type': 'array', 'minItems': 4, 'maxItems': 12,
            'items': obj({'question': STR, 'target_prompt_ids': STRINGS})},
})
BLOCK = obj({'text': STR, 'citations': {'type': 'array', 'items': REF}})
DRAFT = obj({
    'title': STR, 'meta_description': META_DESCRIPTION, 'primary_keyword': STR, 'secondary_keywords': STRINGS,
    'excerpt': BLOCK,
    'sections': {'type': 'array', 'minItems': 1, 'maxItems': 20, 'items': obj({
        'id': STR, 'heading': STR, 'level': {'type': 'integer', 'enum': [2, 3]},
        'target_prompt_ids': STRINGS,
        'paragraphs': {'type': 'array', 'items': BLOCK},
        'list': {'type': 'array', 'items': BLOCK},
        'table': {'type': 'array', 'items': {'type': 'array', 'items': BLOCK}},
    })},
    'faq': {'type': 'array', 'minItems': 4, 'maxItems': 12, 'items': obj({
        'question': STR, 'answer': BLOCK, 'target_prompt_ids': STRINGS,
    })},
})
DRAFT['properties'].update(faq_intro=BLOCK, missing_info=STRINGS)
DRAFT['properties']['sections']['items']['properties']['format'] = FORMAT


def prompt_set(values):
    validate({'type': 'array', 'minItems': 1, 'maxItems': 100, 'items': PROMPT}, values, 'Target prompts')
    if len({p['id'] for p in values}) != len(values):
        raise ProviderError('invalid_output', 'Target prompt ID bị trùng.')
    return copy.deepcopy(values)


def mapped_prompts(value):
    return {pid for section in value['sections'] + value['faq'] for pid in section['target_prompt_ids']}


def validate_outline(value, prompts):
    validate(OUTLINE, value, 'OutlinePlan')
    if value['target_prompts'] != prompts:
        raise ProviderError('invalid_output', 'Outline phải giữ nguyên tập prompt đầu vào.')
    ids = [s['id'] for s in value['sections']]
    if len(set(ids)) != len(ids) or any(s.startswith('faq-') for s in ids):
        raise ProviderError('invalid_output', 'Section ID bị trùng hoặc dùng tiền tố faq-.')
    expected = {p['id'] for p in prompts}
    if mapped_prompts(value) != expected:
        raise ProviderError('invalid_output', 'Outline phải ánh xạ đủ prompt, không thêm prompt ID.')
    if value['sections'][0]['level'] != 2:
        raise ProviderError('invalid_output', 'Outline phải bắt đầu từ H2.')
    title_text = value['title'].strip()
    if not 8 <= len(title_text) <= 70:
        raise ProviderError(
            'invalid_output',
            'Tiêu đề dàn ý cần dài 8-70 ký tự.',
            details=[{
                'path': 'title',
                'rule': 'maxLength' if len(title_text) > 70 else 'minLength',
                'expected': f'Rút gọn hoặc bổ sung tiêu đề về 8-70 ký tự (hiện {len(title_text)} ký tự) và giữ nguyên từ khóa chính.',
            }],
            output=value,
        )
    keyword = value['primary_keyword'].strip().casefold()
    missing_keyword = [
        {'path': path, 'rule': 'keyword', 'expected': value['primary_keyword']}
        for path, text in [('title', value['title']), ('sections.0.heading', value['sections'][0]['heading']),
                           ('meta_description', value['meta_description'])]
        if not keyword or keyword not in text.casefold()
    ]
    if missing_keyword:
        raise ProviderError('invalid_output', 'Từ khóa chính phải xuất hiện nguyên cụm trong tiêu đề, H2 đầu và mô tả SEO.',
                            details=missing_keyword, output=value)
    eligible = {pid for s in value['sections'] if s['level'] == 2 for pid in s['target_prompt_ids']}
    eligible.update(pid for f in value['faq'] for pid in f['target_prompt_ids'])
    if eligible != expected:
        raise ProviderError('invalid_output', 'Target prompt phải được H2 hoặc FAQ trả lời.')
    seen_headings = {' '.join(words('Câu hỏi thường gặp')): 'faq-intro'}
    dup_details = []
    for idx, sec in enumerate(value['sections']):
        norm_h = ' '.join(words(sec['heading']))
        if not norm_h or norm_h in seen_headings:
            dup_details.append({
                'path': f'sections.{idx}.heading',
                'rule': 'duplicate_heading',
                'expected': f"Đổi heading khác với '{seen_headings.get(norm_h, '')}'; mỗi mục H2/H3 phải có tiêu đề riêng.",
            })
        else:
            seen_headings[norm_h] = f'sections.{idx}.heading'
    for idx, item in enumerate(value['faq']):
        norm_q = ' '.join(words(item['question']))
        if not norm_q or norm_q in seen_headings:
            dup_details.append({
                'path': f'faq.{idx}.question',
                'rule': 'duplicate_heading',
                'expected': f"Đổi câu hỏi FAQ khác với '{seen_headings.get(norm_q, '')}'; không lặp nguyên văn heading H2 xuống FAQ.",
            })
        else:
            seen_headings[norm_q] = f'faq.{idx}.question'
    if dup_details:
        raise ProviderError(
            'invalid_output',
            'Heading mục chính và câu hỏi FAQ không được rỗng hoặc trùng nhau.',
            details=dup_details,
            output=value,
        )
    return value


def shorten_primary_keyword(outline, max_words=6):
    """A long keyword (often the whole title) is hard to keep verbatim in the meta description.

    A word prefix of a phrase that already appears verbatim in title, first H2 and meta also appears there,
    so shortening to a prefix keeps every keyword placement rule satisfied.
    """
    keyword = ' '.join(str(outline.get('primary_keyword') or '').split())
    parts = keyword.split()
    if len(parts) <= max_words:
        return outline
    fields = [outline['title'], outline['sections'][0]['heading'], outline['meta_description']]
    for n in range(max_words, 2, -1):
        prefix = ' '.join(parts[:n])
        if all(prefix.casefold() in field.casefold() for field in fields):
            outline['primary_keyword'] = prefix
            return outline
    return outline


def draft_schema(sources, max_citations=None):
    pairs = [ref for s in sources for c in s.get('chunks', [])
             if not c.get('security', {}).get('suspicious')
             for ref in [{'sourceId': s['id'], 'chunkId': c['id']}]]
    if not pairs:
        raise ProviderError('missing_sources', 'Chưa có chunk an toàn để viết bài.')
    schema = copy.deepcopy(DRAFT)

    def bind(node):
        if isinstance(node, dict):
            if max_citations is not None and node.get('items') == REF:
                node.update(maxItems=max_citations, uniqueItems=True)
            if node.get('properties') == REF['properties']:
                node['properties'] = {
                    'sourceId': {**STR, 'enum': list(dict.fromkeys(r['sourceId'] for r in pairs))},
                    'chunkId': {**STR, 'enum': list(dict.fromkeys(r['chunkId'] for r in pairs))},
                }
            else:
                for child in node.values():
                    bind(child)
        elif isinstance(node, list):
            for child in node:
                bind(child)
    bind(schema)
    return schema


def draft_batch_request_schema(sections_subset, outline, sources, include_metadata=True, include_faq=True):
    base = draft_schema(sources, max_citations=3)
    props = base['properties']['sections']['items']['properties']
    sections = {}
    for section in sections_subset:
        body = obj({'heading': {**STR, 'maxLength': 180},
                    **{field: copy.deepcopy(props[field]) for field in ['paragraphs', 'list', 'table']}})
        if section['level'] == 2:
            body['properties']['answer_first'] = copy.deepcopy(base['properties']['excerpt'])
            body['properties']['answer_first']['properties']['text'] = {**STR, 'maxLength': 350}
            body['required'].append('answer_first')
        if section['format'] == 'table':
            body['properties']['table']['minItems'] = 2
            body['properties']['table']['items']['minItems'] = 2
        if section['format'] in {'list', 'steps'}:
            body['properties']['list']['minItems'] = 1
        sections[section['id']] = body

    schema_props = {
        'sections': obj(sections),
        'missing_info': STRINGS,
    }
    from .supplemental_research import REQUESTS
    schema_props['research_requests'] = copy.deepcopy(REQUESTS)
    required = ['sections', 'missing_info']

    if include_metadata:
        schema_props = {
            'title': {'type': 'string', 'minLength': 8, 'maxLength': 180},
            'meta_description': base['properties']['meta_description'],
            'excerpt': copy.deepcopy(base['properties']['excerpt']),
            **schema_props,
        }
        required = ['title', 'meta_description', 'excerpt'] + required

    if include_faq:
        schema_props.update({
            'faq_intro': copy.deepcopy(base['properties']['excerpt']),
            'faq': obj({f'faq-{i + 1}': obj({'question': {**STR, 'maxLength': 180},
                                            **copy.deepcopy(base['properties']['excerpt']['properties'])})
                        for i in range(len(outline['faq']))}),
        })
        required = required + ['faq_intro', 'faq']

    return {'type': 'object', 'properties': schema_props, 'required': required, 'additionalProperties': False}


def draft_request_schema(outline, sources):
    return draft_batch_request_schema(outline['sections'], outline, sources, include_metadata=True, include_faq=True)


def draft_output(value):
    sections = {}
    for section in value['sections']:
        body = {key: copy.deepcopy(section[key]) for key in ['heading', 'paragraphs', 'list', 'table']}
        if section['level'] == 2:
            body['answer_first'] = body['paragraphs'].pop(0)
        sections[section['id']] = body
    return {'title': value['title'], 'meta_description': value['meta_description'],
            'research_requests': [],
            'excerpt': copy.deepcopy(value['excerpt']), 'sections': sections,
            'faq_intro': copy.deepcopy(value['faq_intro']), 'missing_info': copy.deepcopy(value.get('missing_info', [])),
            'faq': {f'faq-{i + 1}': {'question': item['question'], **copy.deepcopy(item['answer'])}
                    for i, item in enumerate(value['faq'])}}


def has_numeric_evidence(sources):
    return any(re.search(r'\d', c['quote']) for source in sources for c in source.get('chunks', [])
               if not c.get('security', {}).get('suspicious'))


def validate_source_limits(value, sources, *, allowed_texts=()):
    if has_numeric_evidence(sources):
        return
    allowed_digit_tokens = {
        word.casefold()
        for text in (allowed_texts or ())
        for word in words(str(text or ''))
        if re.search(r'\d', word)
    }
    errors = []

    def visit(node, path):
        if isinstance(node, dict):
            for key, child in node.items():
                if key == 'research_requests':
                    continue
                if key in {'text', 'title', 'meta_description', 'heading', 'question'} and isinstance(child, str):
                    bad = [word for word in words(child)
                           if re.search(r'\d', word) and word.casefold() not in allowed_digit_tokens]
                    if bad:
                        bad_sample = ', '.join(dict.fromkeys(bad[:4]))
                        errors.append({'path': '.'.join(path + [key]), 'rule': 'numeric_evidence',
                                       'expected': f'Bỏ các chữ số chưa có trong nguồn ({bad_sample}); dùng diễn đạt định tính.'})
                else:
                    visit(child, path + [key])
        elif isinstance(node, list):
            for i, child in enumerate(node):
                visit(child, path + [str(i)])
    visit(value, [])
    if errors:
        raise ProviderError('invalid_output', 'Nguồn chưa có số liệu; Writer phải bỏ số liệu và ghi thông tin còn thiếu.',
                            details=errors[:8], output=value)


def numeric_gaps(claims):
    """Quantities that fact-check reported as lacking a Tier A or two independent Tier B sources."""
    from .evidence_assessment import number_tokens
    return [{'numbers': numbers, 'words': set(words(c['text'])), 'text': c['text']}
            for c in claims
            if c.get('abstainReason') == 'tier_insufficient' and c.get('verdict') != 'supported'
            for numbers in [number_tokens(' '.join(words(c['text'])))] if numbers]


def _format_number_token(token):
    if isinstance(token, tuple):
        parts = [f"{p:g}" if isinstance(p, float) else str(p) for p in token if p is not None and str(p) != '']
        return ' '.join(parts)
    return f"{token:g}" if isinstance(token, float) else str(token)


def forbidden_numeric_summary(claims):
    """Compact list of unsupported quantities Writer must drop across every field in this revision."""
    seen = set()
    summary = []
    for gap in numeric_gaps(claims):
        nums = tuple(sorted({_format_number_token(n) for n in gap['numbers']}))
        if nums in seen:
            continue
        seen.add(nums)
        summary.append({'numbers': list(nums), 'claim': gap['text'][:180]})
    return summary[:10]


def validate_numeric_repair(value, sources, claims):
    """Reject a retry only when it states the same unsupported quantity again.

    A sentence counts as the rejected claim when it carries every number of that claim and reuses
    at least half of its words, so adding a hedge such as "khoảng" does not hide it. Another
    sentence that merely shares a digit is not the rejected claim; fact-check still judges it.
    Callers pass only the claims that belong to the text being validated.
    Collects every offending path/sentence in the batch so Writer or Supervisor can fix all of
    them in a single pass rather than failing one sentence per retry.
    """
    from .evidence_assessment import number_tokens
    from .evidence_policy import numerical_tier_sufficient
    gaps = numeric_gaps(claims)
    if not gaps:
        return
    bank = {(s['id'], c['id']): {**c, 'sourceId': s['id'],
                                 **{k: s[k] for k in ('domain', 'snapshotId', 'effectiveTrustTier', 'trustTier') if k in s}}
            for s in sources for c in s.get('chunks', []) if not c.get('security', {}).get('suspicious')}

    def restates(gap, sentence_words):
        return (gap['numbers'] <= number_tokens(' '.join(sentence_words))
                and 2 * len(gap['words'] & set(sentence_words)) >= len(gap['words']))

    errors = []
    seen = set()

    def visit(node, path):
        if isinstance(node, list):
            for i, child in enumerate(node):
                visit(child, path + [str(i)])
        elif isinstance(node, dict):
            for key, child in node.items():
                if key in {'citations', 'research_requests', 'missing_info'}:
                    continue
                if isinstance(child, str) and key in {'text', 'heading', 'title', 'meta_description', 'question'}:
                    cited = [bank[pair] for r in node.get('citations', [])
                             if (pair := (r['sourceId'], r['chunkId'])) in bank]
                    field_path = '.'.join(path + [key])
                    for sentence in re.split(r'(?<=[.!?])\s+', child):
                        sentence_words = words(sentence)
                        for gap in gaps:
                            backing = [c for c in cited if gap['numbers'] <= number_tokens(c['quote'])]
                            if restates(gap, sentence_words) and not numerical_tier_sufficient(backing):
                                nums = sorted({_format_number_token(n) for n in gap['numbers']})
                                sig = (field_path, sentence.strip()[:120], tuple(nums))
                                if sig not in seen:
                                    seen.add(sig)
                                    errors.append({
                                        'path': field_path,
                                        'rule': 'numeric_tier',
                                        'numbers': nums,
                                        'expected': (
                                            f'Câu "{sentence.strip()[:200]}" nêu lại số liệu ({", ".join(nums)}) chưa đủ nguồn. '
                                            'Trích một nguồn Tier A hoặc hai nguồn Tier B độc lập có số liệu đó; '
                                            'nếu không có, bỏ hẳn con số và viết định tính, không rào đón.'
                                        ),
                                    })
                                break
                else:
                    visit(child, path + [key])

    visit(value, [])
    if errors:
        raise ProviderError(
            'invalid_output',
            'Số liệu đã bị báo thiếu Tier vẫn còn trong bản sửa.',
            details=errors[:12],
            output=value,
        )


def validate_excerpt_is_summary(value, opening_id):
    opening = value['sections'].get(opening_id, {}).get('answer_first', {}).get('text', '')
    excerpt = value.get('excerpt', {}).get('text', '')
    if opening and excerpt and words(opening) == words(excerpt):
        raise ProviderError('invalid_output', 'Excerpt chép nguyên đoạn mở đầu.', output=value,
                            details=[{'path': 'excerpt.text', 'rule': 'excerpt_duplicate',
                                      'expected': 'Viết tóm tắt riêng, không chép answer_first.'}])


def _norm_block(text):
    return ' '.join(words(text))


def _long_sentences(text):
    return {
        tuple(w)
        for sent in re.split(r'(?<=[.!?])\s+', text.strip())
        for w in [words(sent)]
        if len(w) >= 12
    }


def _looks_like_table_header(row):
    return bool(row) and all(
        not cell.get('citations')
        and 1 <= len(words(cell.get('text', ''))) <= 8
        and not str(cell.get('text', '')).strip().endswith(('.', '!'))
        for cell in row
    )


def _looks_like_table_data(row):
    if not row:
        return False
    data_cells = sum(
        1 for cell in row
        if cell.get('citations')
        or len(words(cell.get('text', ''))) >= 9
        or str(cell.get('text', '')).strip().endswith('.')
    )
    return data_cells * 2 >= len(row)


def expand_sections(value, sections):
    result = []
    for section in sections:
        body = copy.deepcopy(value['sections'][section['id']])
        table = body.get('table') or []
        if table and (len(table) < 2 or len({len(row) for row in table}) > 1 or max(len(row) for row in table) < 2):
            raise ProviderError('invalid_output', 'Bảng phải có hàng tiêu đề và ít nhất một hàng dữ liệu, mỗi hàng là một mảng các ô cùng số cột.',
                                output=value, details=[{
                                    'path': f"sections.{section['id']}.table", 'rule': 'table_shape',
                                    'expected': f'Hiện có {len(table)} hàng. table là mảng các hàng; mỗi hàng là mảng ô cùng số cột (ví dụ 3 cột, 1 hàng tiêu đề và 3 hàng dữ liệu).'}])
        if len(table) == 2 and _looks_like_table_data(table[0]) and _looks_like_table_header(table[1]):
            body['table'] = [table[1], table[0]]
        if section['level'] == 2:
            answer = body.pop('answer_first')
            if not words(answer['text']):
                raise ProviderError('invalid_output', 'Answer-first của H2 phải có nội dung.', output=value,
                                    details=[{'path': f"sections.{section['id']}.answer_first.text", 'rule': 'word_count', 'expected': 'Ít nhất một từ'}])
            answer_norm = _norm_block(answer['text'])
            body['paragraphs'] = [p for p in body['paragraphs'] if _norm_block(p['text']) != answer_norm]
            body['paragraphs'].insert(0, answer)

        # Deduplicate verbatim overlap between paragraphs and list items within the same section
        # so Bé Gạo does not trigger geo-duplicate-passages on format="list" / "steps" sections.
        raw_list = body.get('list') or []
        if raw_list and body.get('paragraphs'):
            if section.get('format') in ('list', 'steps') and len(raw_list) >= 2:
                list_norms = {_norm_block(item['text']) for item in raw_list}
                list_sents = set().union(*(_long_sentences(item['text']) for item in raw_list))
                kept_paras = [body['paragraphs'][0]]
                for p in body['paragraphs'][1:]:
                    p_norm = _norm_block(p['text'])
                    p_sents = _long_sentences(p['text'])
                    if p_norm in list_norms or (p_sents and p_sents <= list_sents):
                        continue
                    kept_paras.append(p)
                body['paragraphs'] = kept_paras
            para_norms = {_norm_block(p['text']) for p in body['paragraphs']}
            para_sents = set().union(*(_long_sentences(p['text']) for p in body['paragraphs']))
            dedup_list = []
            seen_list = set()
            for item in raw_list:
                l_norm = _norm_block(item['text'])
                l_sents = _long_sentences(item['text'])
                if not l_norm or l_norm in seen_list or l_norm in para_norms or (l_sents and l_sents & para_sents):
                    continue
                seen_list.add(l_norm)
                dedup_list.append(item)
            if dedup_list or section.get('format') != 'steps':
                body['list'] = dedup_list

        result.append({**{key: copy.deepcopy(section[key]) for key in ['id', 'level', 'format', 'target_prompt_ids']}, **body})
    return result


def expand_draft(value, outline, sources, repair_claims=(), *, allowed_texts=()):
    validate(draft_request_schema(outline, sources), value, 'Writer response')
    validate_source_limits(value, sources, allowed_texts=allowed_texts)
    draft = {key: copy.deepcopy(outline[key]) for key in ['title', 'meta_description', 'primary_keyword', 'secondary_keywords']}
    draft.update(title=value['title'], meta_description=value['meta_description'])
    draft['excerpt'] = value['excerpt']
    draft['sections'] = expand_sections(value, outline['sections'])
    draft['faq'] = [{'question': value['faq'][f'faq-{i + 1}']['question'],
                     'target_prompt_ids': copy.deepcopy(item['target_prompt_ids']),
                     'answer': {key: copy.deepcopy(value['faq'][f'faq-{i + 1}'][key]) for key in ['text', 'citations']}}
                    for i, item in enumerate(outline['faq'])]
    draft.update(faq_intro=copy.deepcopy(value['faq_intro']), missing_info=copy.deepcopy(value['missing_info']))
    validate_numeric_repair(value, sources, repair_claims)
    validate_excerpt_is_summary(value, outline['sections'][0]['id'])
    return validate_draft(draft, outline, sources)


def validate_draft(value, outline, sources):
    validate(draft_schema(sources), value, 'ArticleDraft')
    if value['primary_keyword'] != outline['primary_keyword']:
        raise ProviderError('invalid_output', 'Writer phải giữ từ khóa chính của outline.')
    if [(s['id'], s['level']) for s in value['sections']] != [(s['id'], s['level']) for s in outline['sections']]:
        raise ProviderError('invalid_output', 'Writer phải giữ section ID, thứ tự và cấp heading của outline.')
    expected = {p['id'] for p in outline['target_prompts']}
    if mapped_prompts(value) != expected:
        raise ProviderError('invalid_output', 'Bản thảo phải ánh xạ đủ prompt đã chọn.')
    pairs = {(s['id'], c['id']) for s in sources for c in s.get('chunks', [])
             if not c.get('security', {}).get('suspicious')}
    blocks = [value['excerpt']] + [f['answer'] for f in value['faq']]
    if 'faq_intro' in value:
        blocks.append(value['faq_intro'])
    for section in value['sections']:
        blocks += section['paragraphs'] + section['list'] + [c for row in section['table'] for c in row]
    for block in blocks:
        refs = [(r['sourceId'], r['chunkId']) for r in block['citations']]
        if len(set(refs)) != len(refs) or any(r not in pairs for r in refs):
            raise ProviderError('invalid_output', 'Citation phải trỏ đúng cặp source/chunk của lần chạy.')
    return value
