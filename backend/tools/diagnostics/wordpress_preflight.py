"""Explicit local WordPress configuration check. Never performs network I/O.

Only the CLI reads an env file. Tests inject a mapping into preflight().
"""
import argparse
import json
import os
from pathlib import Path

from backend.api.errors import ApiError
from backend.integrations.wordpress.connection import WordPressConfig, site_origin

REQUIRED = ('WORDPRESS_CLIENT_ID', 'WORDPRESS_CLIENT_SECRET', 'WORDPRESS_REDIRECT_URI',
            'WORDPRESS_PUBLISH_SITE_ID', 'WORDPRESS_PUBLISH_SITE_URL')


def preflight(values):
    values = {key: str(value or '').strip() for key, value in values.items()}
    flexible = values.get('WORDPRESS_ALLOW_ANY_SITE', 'true').lower() != 'false'
    required = REQUIRED[:3] if flexible else REQUIRED
    missing = [key for key in required if not values.get(key)]
    config = WordPressConfig(client_id=values.get('WORDPRESS_CLIENT_ID', ''),
                             client_secret=values.get('WORDPRESS_CLIENT_SECRET', ''),
                             redirect_uri=values.get('WORDPRESS_REDIRECT_URI', ''),
                             publish_site_id=values.get('WORDPRESS_PUBLISH_SITE_ID', ''),
                             publish_site_url=values.get('WORDPRESS_PUBLISH_SITE_URL', ''))
    issues = []
    if all(key not in missing for key in REQUIRED[:3]) and not config.configured:
        issues.append('OAuth app/callback chưa hợp lệ. Client ID phải là số và callback phải trỏ về /api/wordpress/callback trên localhost hoặc domain HTTPS.')
    public_url = values.get('FOLIA_PUBLIC_URL', '').rstrip('/')
    if config.configured and public_url and public_url != config.origin:
        issues.append('WORDPRESS_REDIRECT_URI phải cùng địa chỉ và cổng với FOLIA_PUBLIC_URL.')
    if not flexible:
        if not config.publish_site_id.isdecimal() or int(config.publish_site_id or '0') <= 0:
            issues.append('WORDPRESS_PUBLISH_SITE_ID phải là ID số dương của site thử nghiệm.')
        try:
            site_origin(config.publish_site_url)
        except ApiError:
            issues.append('WORDPRESS_PUBLISH_SITE_URL phải là origin HTTPS của đúng site thử nghiệm.')
    return {'allowAnySite': flexible, 'configurationReady': not missing and not issues, 'missingVariables': missing,
            'issues': issues, 'fixturePublishingEnabled': values.get('WORDPRESS_ALLOW_FIXTURE_PUBLISH', '').lower() == 'true',
            'networkCalls': 0, 'liveVerified': False,
            'nextSteps': ['Lấy Client ID và Client Secret tại https://developer.wordpress.com/apps/ rồi điền vào .env.',
                          'Nạp cấu hình với docker compose up -d backend hoặc khởi động lại backend cục bộ. Cấp quyền OAuth trong tòa soạn.',
                          'Kiểm GET /api/wordpress/publication-config; chuẩn bị báo cáo thật và reviewer.',
                          'Kiểm tra một draft được cho phép. Chỉ nghiệm thu xuất bản khi WordPress giữ đủ nội dung và JSON-LD.']}


def main():
    from dotenv import dotenv_values
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', default='.env')
    args = parser.parse_args()
    path = Path(args.env_file)
    values = {**dotenv_values(path), **os.environ} if path.exists() else dict(os.environ)
    report = {**preflight(values), 'envFileExists': path.exists()}
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report['configurationReady'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
