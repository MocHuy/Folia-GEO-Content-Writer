"""Offline evidence for UC-06, UC-10 and UC-11 in the shared admin report."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.tools.evaluations.eval_n5_schema import run as run_schema
from backend.mcp_gateway.demo import run as run_mcp
from backend.tools.demos.n5_demo import run as run_wordpress


SCHEMA_EXPECTATIONS = {
    'faq_verbatim': 'FAQPage giữ nguyên văn câu hỏi và câu trả lời.',
    'special_characters': 'Đọc lại JSON không đổi nội dung; không đóng thẻ script sớm.',
    'howto_order': 'HowTo chỉ chứa bước có trong bài, đúng thứ tự.',
    'no_faq_or_steps': 'Chỉ có Article và Organization.',
    'invented_rating_rejected': 'Từ chối rating không có nguồn.',
    'invented_rating_repaired': 'Bản sửa hợp lệ, không có rating, sau đúng một lần sửa.',
    'missing_brand': 'Từ chối khi thiếu thông tin tác giả và nhà xuất bản.',
    'repair_limit': 'Từ chối khi vẫn sai sau hai lần sửa.',
    'modified_date': 'dateModified khớp ngày sửa của bài mẫu.',
}


def case(case_id, title, expected, actual, passed):
    return {'id': case_id, 'title': title, 'expected': expected, 'actual': actual, 'passed': passed}


def suite(cases):
    return {'cases': cases, 'passed': sum(row['passed'] for row in cases), 'total': len(cases)}


def evaluate_schema():
    cases = []
    for row in run_schema()['cases']:
        result = 'JSON-LD hợp lệ' if row['valid'] else 'JSON-LD bị từ chối'
        result += f", {row['repairs']} lần sửa"
        if row['valid']:
            result += f", {row['unsupportedFields']} trường lệch nguồn mẫu"
        passed = row['passed'] and row['unsupportedFields'] in (None, 0)
        result += ', Khớp điều kiện' if passed else ', Lệch điều kiện'
        cases.append(case(row['case'], row['check'], SCHEMA_EXPECTATIONS[row['case']], result, passed))
    return suite(cases)


def evaluate_wordpress(directory):
    result = run_wordpress(directory)
    status = result['blockedBeforeConfirmationHTTP']
    before = result['writesBeforeConfirmation']
    uncertain = result['afterLostResponse']
    resolved = result['afterReconciliation']['state']
    writes = result['calls']['writes']
    return suite([
        case('confirmation', 'Thực thi trước khi xác nhận', 'HTTP 409, 0 lượt ghi',
             f'HTTP {status}, {before} lượt ghi', status == 409 and before == 0),
        case('lost-response', 'WordPress giả lập nhận ghi nhưng mất phản hồi', 'uncertain', uncertain,
             uncertain == 'uncertain'),
        case('reconcile', 'Đối soát sau khi mất phản hồi', 'succeeded, tổng 1 lượt ghi giả lập',
             f'{resolved}, tổng {writes} lượt ghi giả lập', resolved == 'succeeded' and writes == 1),
    ])


def evaluate_mcp():
    result = asyncio.run(run_mcp())
    tools = result['tools']
    resources = [uri.rsplit('/', 1)[-1] for uri in result['resources']]
    expected_tools = {'kb_search', 'fetch_url', 'check_similarity', 'validate_schema', 'wp_create_draft'}
    expected_resources = {'brand', 'style-guide', 'allowlist'}
    return suite([
        case('tools', 'Liệt kê công cụ qua stdio', 'Đúng 5 công cụ theo hợp đồng', '\n'.join(sorted(tools)),
             len(tools) == 5 and set(tools) == expected_tools),
        case('resources', 'Liệt kê tài nguyên và đọc hồ sơ thương hiệu mẫu', 'Đúng 3 tài nguyên; đọc được brand',
             '\n'.join([*sorted(resources), '', 'Đọc được brand' if result['brand'] else 'Thiếu brand']),
             len(resources) == 3 and set(resources) == expected_resources and bool(result['brand'])),
        case('search', 'Gọi kb_search từ MCP client', 'Trả đoạn trích từ kho nguồn mẫu',
             'Có đoạn trích' if result['searchSucceeded'] else 'Không có đoạn trích', result['searchSucceeded']),
        case('draft-denied', 'Scope read gọi wp_create_draft', 'Bị từ chối với mã forbidden',
             'forbidden' if result['readScopeDraftBlocked'] else 'Không trả forbidden', result['readScopeDraftBlocked']),
    ])


def evaluate_publishing(scratch):
    with TemporaryDirectory(dir=scratch, prefix='publishing-eval-') as directory:
        return {'schema': evaluate_schema(), 'wordpress': evaluate_wordpress(Path(directory)), 'mcp': evaluate_mcp()}
