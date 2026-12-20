"""Safe user-facing messages for workflow transport failures."""

STAGE_LABELS = {
    'research-answer': 'Tổng hợp câu trả lời nghiên cứu',
    'article-categories': 'Phân loại chủ đề bài',
    'outline': 'Lập dàn ý',
    'writer': 'Viết bài',
    'claim-extraction': 'Tách khẳng định',
    'fact-check': 'Đối chiếu bằng chứng',
    'kb-search': 'Kiểm duyệt và cắt lọc nguồn',
    'source-curation': 'Kiểm duyệt và cắt lọc nguồn',
    'source-moderation': 'Kiểm duyệt nguồn',
    'workflow': 'Xử lý bài',
    'web-search': 'Tìm nguồn web',
    'research': 'Nghiên cứu nguồn',
    'research-query': 'Mở rộng từ khóa nghiên cứu',
    'research-relevance': 'Đánh giá độ liên quan của nguồn',
    'editor': 'Biên tập toàn bài',
    'supervisor': 'Giám sát và điều phối',
}

TRANSPORT_FAILURE_DETAILS = {
    'timeout_read': 'Hết thời gian chờ phản hồi từ dịch vụ AI.',
    'timeout_connect': 'Hết thời gian chờ thiết lập kết nối tới dịch vụ AI.',
    'timeout_write': 'Hết thời gian gửi yêu cầu tới dịch vụ AI.',
    'timeout_pool': 'Hết thời gian chờ kết nối khả dụng để gửi yêu cầu tới dịch vụ AI.',
    'timeout': 'Yêu cầu tới dịch vụ AI hết thời gian chờ, chưa rõ ở khâu nào.',
    'connection': 'Kết nối tới dịch vụ AI bị lỗi. Kiểm tra mạng và địa chỉ dịch vụ.',
}


def workflow_failure_message(failure, fallback=None):
    failure = failure or {}
    detail = TRANSPORT_FAILURE_DETAILS.get(failure.get('code'), fallback)
    if detail is None:
        return None
    stage_label = STAGE_LABELS.get(failure.get('stage'), STAGE_LABELS['workflow'])
    return f'{stage_label}: {detail}'
