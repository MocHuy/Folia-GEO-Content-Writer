"""Opt-in one-profile B03 trial using the existing provider adapter.

Default: no input/config reads and no client construction. Never loads dotenv,
imports fixtures, saves workspace state, or participates in offline eval.
"""
import json
import math
from pathlib import Path
import sys

from backend.domains.brand.prompt_generation import PromptGenerationError, generate_prompts, prepare_inputs
from backend.llm.client import Client

from backend.tools.trials.support import TrialParser, MAX_PROFILE_BYTES


def main(argv=None, *, environ=None, client_factory=Client, output=None):
    output = output if output is not None else sys.stdout
    recorder = None
    output_recorder = None

    def emit(value):
        value['diagnostic_status'] = value.get('error', {}).get('provider_diagnostic_status',
                                                              {'state': 'not_applicable', 'fields': {}})
        value['http_debug'] = recorder.summary() if recorder is not None else {'enabled': False, 'status': 'disabled', 'files': []}
        value['output_debug'] = output_recorder.summary() if output_recorder is not None else {'enabled': False, 'status': 'disabled', 'files': []}
        print(json.dumps(value, ensure_ascii=False, indent=2), file=output)

    def fail(code, message, limits=None):
        value = PromptGenerationError(code, message).as_dict()
        if limits is not None:
            value['limits'] = limits
        emit(value)
        return 2

    parser = TrialParser(description='B03: thử một BrandProfile và 1–3 chủ đề; provider mặc định tắt.')
    parser.add_argument('--enable-provider', action='store_true')
    parser.add_argument('--brand-file', type=Path, help='File JSON BrandProfile B01 UTF-8, không phải batch.')
    parser.add_argument('--topic', action='append', help='Một chủ đề; lặp --topic tối đa ba lần.')
    parser.add_argument('--max-repairs', type=int, choices=(0, 1, 2), default=0)
    parser.add_argument('--read-timeout', type=float, default=120, help='Read timeout giây cho riêng lần thử; mặc định 120, phải hữu hạn và >0.')
    parser.add_argument('--debug-http-errors', action='store_true', help='Opt-in: lưu phản hồi lỗi đã lọc vào ignored .local/prompt-http-debug/.')
    parser.add_argument('--debug-invalid-output', action='store_true', help='Opt-in: lưu JSON sai schema hoặc content invalid_json đã lọc, kèm attempt/lý do/vị trí parse vào ignored .local/prompt-output-debug/. Dữ liệu vẫn riêng tư.')
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return fail('invalid_arguments', 'Tham số không hợp lệ; xem --help. --max-repairs chỉ nhận 0, 1 hoặc 2.')
    if not math.isfinite(args.read_timeout) or args.read_timeout <= 0:
        return fail('invalid_arguments', '--read-timeout phải là số hữu hạn lớn hơn 0.')
    if not args.enable_provider:
        emit(dict(status='disabled', provider_calls=0,
                  message='Chưa bật --enable-provider; không đọc hồ sơ, cấu hình hoặc tạo client.'))
        return 0
    limits = dict(profiles=1, max_repairs=args.max_repairs, max_json_calls=1 + args.max_repairs,
                  max_transport_attempts=3 * (1 + args.max_repairs), max_output_tokens_per_call=12000)
    limits['timeout_seconds'] = dict(connect=120, read=args.read_timeout, write=120, pool=120)
    if args.brand_file is None:
        return fail('brand_file_required', 'Cần --brand-file cho một BrandProfile B01.', limits)
    try:
        with args.brand_file.open('rb') as stream:
            raw = stream.read(MAX_PROFILE_BYTES + 1)
        if len(raw) > MAX_PROFILE_BYTES:
            return fail('profile_too_large', 'File BrandProfile tối đa 262.144 byte.', limits)
        brand = json.loads(raw.decode('utf-8-sig'))  # Accept PowerShell UTF-8 BOM without changing source strings.
        prepare_inputs(brand, args.topic)
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        if isinstance(error, PromptGenerationError):
            emit(dict(**error.as_dict(), limits=limits))
            return 2
        return fail('invalid_brand_file', 'Không đọc được JSON BrandProfile UTF-8 hợp lệ.', limits)
    # Reach configuration/client only after B01 + readiness + topic/security validation.
    if environ is None:
        import os
        environ = os.environ
    key = environ.get('UPSTAGE_API_KEY', '').strip()
    if not key:
        return fail('provider_unconfigured', 'Chưa có UPSTAGE_API_KEY trong môi trường tiến trình.', limits)
    try:
        client_options = {}
        if args.read_timeout != 120:
            client_options['read_timeout'] = args.read_timeout
        if args.debug_http_errors:
            from backend.tools.diagnostics.provider_http_debug import HttpErrorRecorder
            recorder = HttpErrorRecorder(key)
            client_options['http_error_observer'] = recorder
        if args.debug_invalid_output:
            from backend.tools.diagnostics.provider_output_debug import InvalidOutputRecorder
            output_recorder = InvalidOutputRecorder(key)
            client_options['invalid_output_observer'] = output_recorder
        client = client_factory(key, environ.get('UPSTAGE_MODEL', 'solar-mini4'),
                                environ.get('UPSTAGE_BASE_URL', 'https://api.upstage.ai/v1'), **client_options)
        result = generate_prompts(brand, args.topic, client, max_repairs=args.max_repairs)
    except PromptGenerationError as error:
        emit(dict(**error.as_dict(), limits=limits))
        return 1
    except Exception:
        emit(dict(**PromptGenerationError('trial_failed', 'Không tạo hoặc chạy được client; không tạo PromptSet.').as_dict(),
                  limits=limits))
        return 1
    emit(dict(result=result, limits=limits,
              note='Chỉ kiểm quy tắc B03; chưa đánh giá ngữ nghĩa/B04. Không tự lưu workspace.'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
