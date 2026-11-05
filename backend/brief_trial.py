"""One-brief opt-in trial; never imported by offline eval or app startup.

Default is disabled. Uses the existing Client and UPSTAGE_* process environment,
never loads .env. Call with an injected factory/environ in automated tests.
"""
import argparse
import json
from pathlib import Path
import sys

from .brand_brief import BriefAnalysisError, analyze_brief, validate_brief
from .provider import Client


def main(argv=None, *, environ=None, client_factory=Client, output=None):
    parser = argparse.ArgumentParser(description='B02: thử một brief; mặc định không gọi provider.')
    parser.add_argument('--enable-provider', action='store_true')
    parser.add_argument('--brief-file', type=Path, help='Một file UTF-8 chứa một brief, không phải batch.')
    parser.add_argument('--max-repairs', type=int, choices=(0, 1, 2), default=0)
    args = parser.parse_args(argv)
    output = output or sys.stdout

    def emit(value):
        print(json.dumps(value, ensure_ascii=False, indent=2), file=output)

    if not args.enable_provider:
        emit(dict(status='disabled', provider_calls=0,
                  message='Chưa bật --enable-provider; không đọc brief, cấu hình hay gọi client.'))
        return 0
    if args.brief_file is None:
        parser.error('--enable-provider cần --brief-file cho đúng một brief.')
    try:
        # Bound bytes before decoding; also reject invalid UTF-8 rather than changing offsets.
        with args.brief_file.open('rb') as stream:
            raw = stream.read(48_001)
        if len(raw) > 48_000:
            raise BriefAnalysisError('brief_too_long', 'File brief vượt 48.000 byte UTF-8.')
        brief = validate_brief(raw.decode('utf-8'))
    except (OSError, UnicodeError):
        emit(dict(error=dict(code='invalid_brief_file', message='Không đọc được file brief UTF-8.')))
        return 2
    except BriefAnalysisError as error:
        emit(error.as_dict())
        return 2
    if environ is None:
        import os
        environ = os.environ  # Same configuration keys as backend/__main__.py; no dotenv loader.
    key = environ.get('UPSTAGE_API_KEY', '').strip()
    if not key:
        emit(dict(error=dict(code='provider_unconfigured', message='Chưa có UPSTAGE_API_KEY trong môi trường tiến trình.')))
        return 2
    try:
        client = client_factory(key, environ.get('UPSTAGE_MODEL', 'solar-mini4'),
                                environ.get('UPSTAGE_BASE_URL', 'https://api.upstage.ai/v1'))
        result = analyze_brief(brief, client, max_repairs=args.max_repairs)
    except BriefAnalysisError as error:
        emit(error.as_dict())
        return 1
    except Exception:
        emit(dict(error=dict(code='trial_failed', message='Không tạo hoặc chạy được client; không tạo hồ sơ.')))
        return 1
    emit(dict(result=result, limits=dict(briefs=1, max_repairs=args.max_repairs,
                                        max_json_calls=1 + args.max_repairs,
                                        max_transport_attempts=3 * (1 + args.max_repairs)),
              note='Chưa được chấm chất lượng/ngữ nghĩa; không tự lưu vào workspace.'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
