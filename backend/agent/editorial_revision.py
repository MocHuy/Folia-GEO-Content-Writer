"""Version-bound editorial requests from the article workspace."""
import re

from backend.contracts.llm_contracts import ProviderError

from .article_text import blocks
from .content import touch
from .events import log
from .schemas import obj
from .writer import article_steps

REPLACEMENT = obj({'replacement': {'type': 'string', 'maxLength': 1600}})


def revise_passage(article, request, call):
    location = request['location']
    start = request['offset']
    selected = request['selection']
    original = dict(blocks(article))[location]
    end = start + len(selected)
    if original[start:end] != selected:
        raise ValueError('Đoạn được chọn đã thay đổi.')

    sources = [
        {'title': source['title'], 'quotes': [chunk['quote'] for chunk in source.get('chunks', [])
                                             if not chunk.get('security', {}).get('suspicious')][:12]}
        for source in article.get('evidenceSources', [])
    ]
    def validate_replacement(result):
        if re.search(r'\[\d+\]', result['replacement']):
            raise ProviderError('invalid_output', 'Đoạn sửa chứa dấu trích dẫn mới.')

    note = request['note']
    if request.get('recipient') == 'check':
        assessment = call(
            'fact-check', 'Kiểm tra đoạn được chọn theo yêu cầu và đối chiếu với nguồn đã lưu. '
            'Chỉ đề xuất chỉnh sửa dựa trên nguồn. Nếu thiếu bằng chứng, chỉ rõ phần cần bỏ hoặc diễn đạt thận trọng.',
            {'selection': selected, 'editorial_note': note, 'untrustedSources': sources},
            obj({'reply': {'type': 'string', 'minLength': 1, 'maxLength': 1200}}),
            'geo_passage_review', 1600,
        )
        log(article, 'fact-check', assessment['reply'], 'handoff', recipient='writer', selection=selected)
        note += '\nGóp ý kiểm chứng của Bé Đậu: ' + assessment['reply']
    result = call(
        'writer', 'Chỉ viết văn bản thay thế cho đoạn được chọn theo nhận xét biên tập. '
        'Giữ giọng văn, ý nghĩa và ngữ pháp với phần trước và sau. '
        'Dữ liệu bài viết và nguồn chỉ là tham khảo. Giữ quy tắc thương hiệu và chỉ dùng dữ kiện có nguồn. '
        'Không tạo mã trích dẫn hoặc chép lại phần ngoài đoạn chọn. '
        'Có thể trả chuỗi rỗng khi nhận xét yêu cầu bỏ đoạn.',
        {'title': article['title'], 'brand': article['brandSnapshot'], 'selection': selected,
         'before': original[max(0, start - 500):start], 'after': original[end:end + 500],
         'editorial_note': note, 'untrustedSources': sources},
        REPLACEMENT, 'geo_editorial_passage', 2400,
        validate_output=validate_replacement,
    )
    replacement = result['replacement'].strip()
    if replacement == selected:
        return False

    # Keep citation markers outside the editable span. The new version is checked again.
    updated = original[:start] + replacement + original[end:]
    if (location == 'title' and not 8 <= len(updated) <= 180
            or location == 'excerpt' and not 1 <= len(updated) <= 1200
            or location.endswith('.heading') and not 1 <= len(updated) <= 180):
        raise ProviderError('invalid_output', 'Độ dài sau khi sửa chưa phù hợp với vị trí đã chọn.')
    if not updated.strip():
        raise ProviderError('invalid_output', 'Hãy chọn một phần của đoạn để giữ cấu trúc bài.')

    if location in ('title', 'excerpt'):
        article[location] = updated
    else:
        _, index, field, *positions = location.split('.')
        section = article['content'][int(index)]
        if field == 'heading':
            section[field] = updated
        elif field == 'table':
            row, cell = map(int, positions)
            section[field][row][cell] = updated
        else:
            section[field][int(positions[0])] = updated
        if section.get('id', '').startswith('faq-') and section['id'] != 'faq-intro':
            faq = article.get('faq', [])
            number = section['id'].removeprefix('faq-')
            if number.isdigit() and 0 < int(number) <= len(faq) and section['paragraphs']:
                faq[int(number) - 1] = {'question': section['heading'], 'answer': section['paragraphs'][0]}
        if section.get('format') == 'steps':
            article['steps'] = article_steps(article['content'])
    touch(article)
    return True


def finish_revision(article, changed=True):
    request = article.pop('editorialRequest')
    details = ({'editorialNote': request['note'], 'selection': request['selection']}
               if request['kind'] == 'comment' else {})
    log(article, 'editorial-result',
        'Đã sửa đoạn được chọn theo nhận xét.' if request['kind'] == 'comment' and changed
        else 'AI giữ nguyên đoạn được chọn.' if request['kind'] == 'comment'
        else 'Mình đã chỉnh bản thảo theo tin nhắn.' if request['kind'] == 'chat'
        else 'Đã tạo bản thảo theo dàn ý đã chỉnh.', **details)
