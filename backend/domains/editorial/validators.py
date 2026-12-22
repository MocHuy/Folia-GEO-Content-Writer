import re

from ...agent.article_text import blocks, body_words, has_phrase, words
from ...agent.retrieval import inspect_text
from ...shared.crypto_utils import clean, content_hash, evidence_hash
from .similarity import compare_similarity, similarity_findings


def finding(rule_id, group, location, message, suggestion, severity='error'):
    return {'rule_id': rule_id, 'group': group, 'severity': severity, 'location': location,
            'message': message, 'suggestion': suggestion}


def validate_article(article, related=(), comparison_sources=None):
    issues = []
    checked = []

    def check(rule_id, group, failures, suggestion, severity='error'):
        checked.append({'rule_id': rule_id, 'group': group})
        issues.extend(finding(rule_id, group, path, message, suggestion, severity) for path, message in failures)

    content = article.get('content', [])
    text_blocks = list(blocks(article))
    total = len(body_words(article))
    title = article.get('title', '')
    keyword = article.get('keyword', '')
    meta = article.get('metaDescription', '')
    brand_blocks = text_blocks + [('metaDescription', meta)]
    check('ui-punctuation', 'brand', [(path, 'Nội dung có dấu gạch ngang dài chưa phù hợp quy tắc giao diện.')
          for path, value in brand_blocks if re.search('[\u2013\u2014]', value)],
          'Dùng dấu phẩy, dấu hai chấm hoặc tách câu; giữ nguyên ý nghĩa.')
    check('seo-title', 'seo', [] if 8 <= len(title) <= 70 else [('title', 'Tiêu đề cần có 8-70 ký tự.')], 'Rút gọn hoặc bổ sung tiêu đề.')
    check('seo-meta', 'seo', [] if 50 <= len(meta) <= 160 else [('metaDescription', 'Meta description cần có 50-160 ký tự.')], 'Bổ sung meta description trong khoảng đã chốt.')
    check('seo-title-keyword', 'seo', [] if has_phrase(title, keyword) else [('title', 'Tiêu đề thiếu từ khóa chính.')], 'Đưa từ khóa chính vào tiêu đề tự nhiên.')
    first_h2 = next(((i, s) for i, s in enumerate(content) if s.get('level', 2) == 2), None)
    check('seo-h2-keyword', 'seo', [] if first_h2 and has_phrase(first_h2[1]['heading'], keyword)
          else [(f'content.{first_h2[0]}.heading' if first_h2 else 'article', 'H2 đầu thiếu từ khóa chính.')], 'Bổ sung từ khóa chính vào H2 đầu.')
    check('seo-meta-keyword', 'seo', [] if has_phrase(meta, keyword) else [('metaDescription', 'Meta description thiếu từ khóa chính.')], 'Bổ sung từ khóa chính vào meta description.')
    bad_headings = []
    previous = 1
    headings = set()
    for i, section in enumerate(content):
        level = section.get('level', 2)
        normalized = ' '.join(words(section['heading']))
        if not normalized or normalized in headings or level not in (2, 3) or level > previous + 1:
            bad_headings.append((f'content.{i}.heading', 'Heading rỗng, trùng hoặc sai cấp.'))
        headings.add(normalized)
        previous = level
    check('seo-headings', 'seo', bad_headings or ([] if content else [('article', 'Bài chưa có heading.')]), 'Dùng H2/H3 đúng cấp và đặt heading riêng cho từng mục.')
    duplicates = [a for a in related if a['id'] != article.get('id') and words(a['title']) == words(title)]
    check('seo-title-unique', 'seo', [('title', 'Tiêu đề trùng bài: ' + a['id']) for a in duplicates], 'Chọn tiêu đề riêng, đối chiếu các bài đã có.')
    links = [path for path, text in text_blocks if re.search(r'\[[^\]]+\]\(/(?!/)[^)]+\)', text)]
    check('seo-internal-link', 'seo', [] if links else [('article', 'Chưa có liên kết nội bộ.')], 'Thêm liên kết tới bài liên quan đã có.', 'warning')
    secondary = article.get('secondaryKeywords', [])
    check('seo-secondary-keywords', 'seo', [('article', f'Thiếu từ khóa phụ: {key}') for key in secondary
          if not any(has_phrase(text, key) for _, text in text_blocks)], 'Bổ sung từ khóa phụ phù hợp ngữ cảnh.', 'warning')
    check('geo-length', 'geo', [] if 800 <= total <= 2000 else [('article', f'Bài có {total} từ; yêu cầu 800-2.000 từ.')], 'Điều chỉnh độ dài bài về 800-2.000 từ.')
    answer_failures = []
    for i, section in enumerate(content):
        if section.get('level', 2) == 2:
            paragraphs = section.get('paragraphs', [])
            if not paragraphs or not 1 <= len(words(paragraphs[0])) <= 60:
                answer_failures.append((f'content.{i}.paragraphs.0' if paragraphs else f'content.{i}.heading', 'H2 cần mở bằng đoạn trả lời dài 1-60 từ.'))
    check('geo-answer-first', 'geo', answer_failures, 'Đặt đoạn trả lời trực tiếp tối đa 60 từ ngay dưới H2.')
    seen_passages, repeated = {}, []
    for i, section in enumerate(content):
        # FAQ answers intentionally restate an answer; inspect the main narrative.
        if section.get('id', '').startswith('faq-'):
            continue
        for field in ('paragraphs', 'list'):
            for j, text in enumerate(section.get(field, [])):
                path = f'content.{i}.{field}.{j}'
                for sentence in re.split(r'(?<=[.!?])\s+', clean(text)):
                    normalized = tuple(words(sentence))
                    if len(normalized) < 12:
                        continue
                    if normalized in seen_passages:
                        repeated.append((path, 'Câu lặp với ' + seen_passages[normalized] + '.'))
                    else:
                        seen_passages[normalized] = path
    check('geo-duplicate-passages', 'geo', repeated,
          'Bỏ câu lặp hoặc viết phần triển khai bổ sung, không chép answer-first hay đoạn văn sang danh sách.')
    tables = [s.get('table', []) for s in content]
    valid_table = any(len(t) >= 2 and len(t[0]) >= 2 and all(len(row) == len(t[0]) for row in t) for t in tables)
    check('geo-table', 'geo', [] if valid_table else [('article', 'Thiếu bảng có header và dữ liệu, ít nhất hai cột.')], 'Thêm một bảng có dữ liệu và các cột nhất quán.')
    faq = article.get('faq', [])
    visible = []
    for item in faq:
        if item.get('question') and item.get('answer') and any(
                s['heading'] == item['question'] and item['answer'] in s.get('paragraphs', []) for s in content):
            visible.append(item['question'])
    check('geo-faq', 'geo', [] if len(set(visible)) >= 4 and len(visible) == len(faq) else [('article', 'Cần ít nhất bốn FAQ khác nhau, khớp nội dung hiển thị.')], 'Viết bốn câu hỏi và câu trả lời, lưu FAQ từ đúng đoạn đang hiển thị.')
    prompts = article.get('targetPrompts', [])
    expected = {p['id'] for p in prompts}
    mapped = {pid for s in content if s.get('level', 2) == 2 or s['heading'] in visible
              if any(clean(v) for v in s.get('paragraphs', [])) for pid in s.get('targetPromptIds', [])}
    coverage = [('article', 'Chưa có tập target prompts.')] if not expected else []
    coverage += [('article', f'Prompt chưa được trả lời: {pid}') for pid in sorted(expected - mapped)]
    coverage += [('article', f'Prompt ID ngoài đầu vào: {pid}') for pid in sorted(mapped - expected)]
    check('geo-coverage', 'geo', coverage, 'Ánh xạ mỗi prompt vào H2 hoặc FAQ có nội dung trả lời.')
    sources = article.get('evidenceSources', [])
    pairs = {(s['id'], c['id']) for s in sources for c in s.get('chunks', []) if not c.get('security', {}).get('suspicious')}
    refs = article.get('citations', [])
    text_by_path = dict(text_blocks)
    source_ids = article.get('sourceIds', [])
    invalid = []
    valid_refs = {}
    for ref in refs:
        path = ref.get('location', '')
        sid = ref.get('sourceId')
        marker = f'[{source_ids.index(sid) + 1}]' if sid in source_ids else ''
        if (sid, ref.get('chunkId')) not in pairs or path not in text_by_path or not marker or marker not in text_by_path[path]:
            invalid.append((path if path in text_by_path else 'article', 'Citation không khớp source/chunk hoặc vị trí hiện tại.'))
        else:
            valid_refs.setdefault(path, set()).add(marker)
    for path, text in text_blocks:
        for marker in re.findall(r'\[\d+\]', text):
            if marker not in valid_refs.get(path, set()):
                invalid.append((path, 'Marker citation chưa có tham chiếu source/chunk hợp lệ.'))
    check('compliance-citation', 'compliance', invalid, 'Chọn lại source/chunk hợp lệ tại đúng vị trí, sau đó kiểm chứng claim.')
    numerical = []
    # Numbers the newsroom itself declared (topic, target prompts, brand description) are not
    # external statistics; claim verification still judges the sentence, citation placement is waived.
    declared_text = ' '.join([
        str(article.get('requestedTopic') or ''),
        *(str(p.get('text') or '') for p in article.get('targetPrompts', []) if isinstance(p, dict)),
        str((article.get('brandSnapshot') or {}).get('description') or ''),
    ])
    declared_numbers = set(re.findall(r'\d+(?:[.,]\d+)?', declared_text))
    for path, text in text_blocks:
        if path == 'title' or path.endswith('.heading'):
            continue
        for sentence in re.split(r'(?<=[.!?])\s+(?!\[\d+\])', text):
            nums = set(re.findall(r'\d+(?:[.,]\d+)?', re.sub(r'\[\d+\]', '', clean(sentence))))
            if nums and nums <= declared_numbers:
                continue
            if re.search(r'\d', clean(sentence)) and not any(marker in sentence for marker in valid_refs.get(path, set())):
                numerical.append((path, 'Câu chứa số liệu chưa có citation hợp lệ ngay trong câu.'))
    check('geo-number-citation', 'geo', numerical, 'Gắn source/chunk cho câu số liệu; bỏ số liệu nếu thiếu bằng chứng.')
    brand = article.get('brandSnapshot', {})
    forbidden = brand.get('forbiddenTerms', brand.get('forbidden', []))
    forbidden = forbidden.split(',') if isinstance(forbidden, str) else forbidden
    check('brand-forbidden', 'brand', [(path, f'Có từ cấm: {term.strip()}') for path, text in brand_blocks
          for term in forbidden if has_phrase(text, term)], 'Thay từ cấm theo hồ sơ thương hiệu.')
    pronouns = brand.get('pronouns')
    if not pronouns:
        voice = brand.get('voice', '')
        if isinstance(voice, dict):
            pronouns = voice.get('pronouns')
        elif 'mình' in voice and 'bạn' in voice:
            pronouns = 'mình - bạn'
    allowed = words(pronouns or '')
    disallowed = [p for p in ['tôi', 'chúng tôi', 'chúng ta', 'quý khách', 'quý vị', 'mày', 'tao', 'mình', 'bạn'] if allowed and not has_phrase(pronouns, p)]
    pronoun_failures = [(path, f'Xưng hô chưa đúng hồ sơ: {term}') for path, text in brand_blocks for term in disallowed if has_phrase(text, term)]
    if not allowed:
        pronoun_failures.append(('article', 'Hồ sơ chưa có quy tắc xưng hô rõ ràng.'))
    check('brand-pronouns', 'brand', pronoun_failures, 'Chốt cách xưng hô trong brand profile rồi dùng nhất quán.',
          'error' if allowed else 'warning')
    key_words = words(keyword)
    all_words = body_words(article)
    hits = sum(all_words[i:i + len(key_words)] == key_words for i in range(len(all_words) - len(key_words) + 1)) if key_words else 0
    density = hits / max(len(all_words), 1)
    check('compliance-keyword-density', 'compliance', [] if density <= .03 else [('article', f'Mật độ từ khóa {density:.2%} vượt 3%.')], 'Giảm số lần lặp từ khóa chính, giữ nội dung tự nhiên.')
    check('compliance-disclosure', 'compliance', [] if article.get('aiDisclosure') is True else [('article', 'Thiếu nhãn nội dung có AI hỗ trợ.')], 'Bật nhãn nội dung có AI hỗ trợ.')
    check('compliance-instructions', 'compliance', [(path, 'Nội dung chứa chỉ dẫn dành cho LLM.') for path, text in brand_blocks if inspect_text(text)['suspicious']], 'Gỡ chỉ dẫn cho LLM khỏi bài viết.')
    similarity = compare_similarity(article, sources if comparison_sources is None else comparison_sources, related)
    overlap = similarity_findings(similarity, source_ids)
    check('compliance-similarity', 'compliance', overlap, 'Viết lại các đoạn trùng và chạy so sánh lại; bổ sung corpus nếu thiếu.')
    return {'contentHash': content_hash(article), 'evidenceHash': evidence_hash(article), 'wordCount': total,
            'keywordDensity': density, 'complete': bool(content) and bool(prompts),
            'passed': not any(i['severity'] == 'error' for i in issues), 'checks': checked,
            'issues': issues, 'similarity': similarity}
