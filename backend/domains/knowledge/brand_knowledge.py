"""Versioned, tenant-local brand context, separate from independent evidence."""
from backend.agent.content import now
from backend.newsroom_scope import assign_source
from .source_retrieval import snapshot

ORIGIN = 'brand-profile'

LABELS = {'name': 'Tên', 'aliases': 'Tên gọi khác', 'detail': 'Chi tiết', 'price': 'Giá',
          'id': 'Mã', 'version': 'Phiên bản', 'text': 'Nội dung', 'status': 'Trạng thái',
          'note': 'Ghi chú', 'description': 'Mô tả', 'evidence_refs': 'Tham chiếu',
          'needs': 'Nhu cầu', 'pain_points': 'Vấn đề', 'goals': 'Mục tiêu'}


def readable(value):
    if isinstance(value, dict):
        return '; '.join(f'{LABELS.get(key, key)}: {readable(item)}' for key, item in value.items()
                         if item not in (None, '', [], {}))
    if isinstance(value, list):
        return ', '.join(readable(item) for item in value)
    return str(value)


def brand_source(brand, scope='default'):
    fields = (
        ('name', 'Thương hiệu'), ('tagline', 'Thông điệp'),
        ('description', 'Giới thiệu và lĩnh vực hoạt động'),
        ('products', 'Sản phẩm và dịch vụ'), ('audience', 'Khách hàng mục tiêu'),
        ('targetAudience', 'Đối tượng mục tiêu'), ('personas', 'Chân dung khách hàng'),
        ('voice', 'Giọng văn'), ('tone', 'Sắc thái'), ('aliases', 'Tên gọi khác'),
        ('competitors', 'Đối thủ do thương hiệu khai báo'),
        ('website', 'Website'), ('websiteDomains', 'Domain thương hiệu'),
        ('forbidden', 'Nội dung cần tránh'), ('forbiddenTerms', 'Từ ngữ cần tránh'),
        ('approvedClaims', 'Tuyên bố được phép sử dụng, vẫn cần bằng chứng'),
        ('unverifiedClaims', 'Tuyên bố chưa được xác minh'),
        ('profileMissingInfo', 'Thông tin còn thiếu'),
        ('profileConfirmedAbsent', 'Thông tin xác nhận không có'),
        ('profileRef', 'Phiên bản hồ sơ'),
    )
    lines = ['# Hồ sơ thương hiệu',
             'Thông tin chính thức do thương hiệu cung cấp, mặc định Tier A, dùng làm căn cứ về thương hiệu. '
             'Không phải bằng chứng độc lập về công dụng, hiệu quả hoặc đối thủ.']
    for key, label in fields:
        value = brand.get(key)
        if value not in (None, '', [], {}):
            text = '\n'.join('- ' + readable(item) for item in value) if isinstance(value, list) else readable(value)
            lines.extend(['## ' + label, text])
    return snapshot(assign_source({
        'id': 'brand-context', 'title': 'Hồ sơ thương hiệu ' + brand.get('name', ''),
        'content': '\n\n'.join(lines), 'origin': ORIGIN, 'collection': 'Thương hiệu',
        'domain': 'brand.internal', 'originalUrl': None, 'trustTier': 'A',
        'textScope': 'brand-context', 'updatedAt': now(),
        'usageBasis': 'Nguồn thương hiệu mặc định Tier A; không phải nguồn độc lập.',
    }, scope))


def sync_brand_knowledge(state, scope='default'):
    """Replace the active pointer; Store retains immutable historical snapshots."""
    source = brand_source(state['brand'], scope)
    previous = next((s for s in state['sources'] if s['id'] == source['id']), None)
    if previous and previous.get('snapshotId') == source['snapshotId']:
        return False
    state['sources'] = [s for s in state['sources'] if s['id'] != source['id']] + [source]
    return True
