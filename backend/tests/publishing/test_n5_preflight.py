import json

from backend.tools.diagnostics.wordpress_preflight import preflight


def test_missing_config_lists_variable_names_and_does_not_call_network():
    report = preflight({})
    assert not report['configurationReady'] and len(report['missingVariables']) == 3
    assert report['networkCalls'] == 0 and not report['liveVerified']


def test_config_check_never_exposes_secrets_or_claims_live_verification():
    values = {'WORDPRESS_CLIENT_ID': '123', 'WORDPRESS_CLIENT_SECRET': 'very-sensitive-test-secret',
              'WORDPRESS_REDIRECT_URI': 'http://localhost:5174/api/wordpress/callback',
              'WORDPRESS_PUBLISH_SITE_ID': '77', 'WORDPRESS_PUBLISH_SITE_URL': 'https://example.wordpress.com',
              'WORDPRESS_ALLOW_ANY_SITE': 'false', 'WORDPRESS_ALLOW_FIXTURE_PUBLISH': 'true'}
    report = preflight(values)
    assert report['configurationReady'] and report['fixturePublishingEnabled']
    assert values['WORDPRESS_CLIENT_SECRET'] not in json.dumps(report)
    assert not report['liveVerified'] and report['networkCalls'] == 0
    values['WORDPRESS_PUBLISH_SITE_URL'] = 'https://token:secret@forbidden.example'
    assert not preflight(values)['configurationReady']


def test_flexible_sites_require_an_app_and_matching_frontend_without_a_pinned_blog():
    values = {'WORDPRESS_CLIENT_ID': '123', 'WORDPRESS_CLIENT_SECRET': 'stub',
              'WORDPRESS_REDIRECT_URI': 'https://folia.pics/api/wordpress/callback',
              'FOLIA_PUBLIC_URL': 'https://folia.pics'}
    assert preflight(values)['configurationReady']
    assert not preflight({**values, 'FOLIA_PUBLIC_URL': 'http://localhost:5174'})['configurationReady']
    assert not preflight({**values, 'WORDPRESS_ALLOW_ANY_SITE': 'false'})['configurationReady']
