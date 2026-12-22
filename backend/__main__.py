"""Explicit runtime entry point; this is the only module that loads .env."""
import os
import uvicorn
from dotenv import load_dotenv
from .app import create_app
from backend.security.account_email import gmail_sender
from backend.llm.provider import configured_client
from backend.integrations.wordpress.connection import WordPressConfig
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_fetch import DEFAULT_DOMAINS

def main():
    load_dotenv()
    from .domains.knowledge.retrieval.provider import warmup_local_embeddings
    warmup_local_embeddings()
    database_url = os.environ.get('DATABASE_URL', '').strip()
    if not database_url.startswith(('postgresql://', 'postgres://')):
        raise SystemExit('Thiết lập DATABASE_URL trỏ đến PostgreSQL trước khi chạy backend.')
    client = configured_client(os.environ)
    wordpress = WordPressConfig(
        client_id=os.environ.get('WORDPRESS_CLIENT_ID', '').strip(),
        client_secret=os.environ.get('WORDPRESS_CLIENT_SECRET', '').strip(),
        redirect_uri=os.environ.get('WORDPRESS_REDIRECT_URI', 'http://localhost:5174/api/wordpress/callback').strip(),
        publish_site_id=os.environ.get('WORDPRESS_PUBLISH_SITE_ID', '').strip(),
        publish_site_url=os.environ.get('WORDPRESS_PUBLISH_SITE_URL', '').strip(),
        allow_fixture_publish=os.environ.get('WORDPRESS_ALLOW_FIXTURE_PUBLISH', '').strip().lower() == 'true',
        embed_jsonld=os.environ.get('WORDPRESS_EMBED_JSONLD', 'true').strip().lower() != 'false',
        allow_any_site=os.environ.get('WORDPRESS_ALLOW_ANY_SITE', 'true').strip().lower() != 'false',
        credential_key=(
            os.environ.get('FOLIA_CREDENTIAL_KEY')
            or os.environ.get('WORDPRESS_CLIENT_SECRET')
            or os.environ.get('PGPASSWORD')
            or ''
        ).strip(),
    )
    research = ResearchService(
        os.environ.get('TAVILY_API_KEY', ''),
        fallback_keys=(os.environ.get('TAVILY_API_KEY_FALLBACK', ''), os.environ.get('TAVILY_API_KEYS', '')),
    )
    from .domains.knowledge.discovery import SafeBrowsing
    research.safety = SafeBrowsing(os.environ.get('GOOGLE_SAFE_BROWSING_API_KEY', ''))
    from backend.llm.config import split_secret_keys
    from backend.llm.embeddings import UpstageEmbeddings
    from backend.security.web_security import WebSecurity
    production = os.environ.get('FOLIA_ENV', '').strip().lower() == 'production'
    security = WebSecurity.from_env(os.environ)
    if production and not security.public_origin.startswith('https://'):
        raise SystemExit('Production cần PUBLIC_ORIGIN là địa chỉ HTTPS chính xác.')
    upstage_keys = split_secret_keys(
        os.environ.get('UPSTAGE_API_KEY', ''),
        os.environ.get('UPSTAGE_API_KEY_FALLBACK', ''),
        os.environ.get('UPSTAGE_API_KEYS', ''),
    )
    app = create_app(database_url, client, wordpress_config=wordpress, research_client=research,
                     embedding_factory=(lambda: UpstageEmbeddings(upstage_keys[0], fallback_keys=upstage_keys[1:])) if upstage_keys else None,
                     web_security=security, seed_default_accounts=not production)
    if production:
        from backend.security.production_auth import require_safe_accounts
        require_safe_accounts(app.state.auth)
    app.state.auth.send_mail = gmail_sender(os.environ)
    app.state.auth.public_url = os.environ.get("FOLIA_PUBLIC_URL", "http://localhost:5174").rstrip("/")
    proxy_ips = os.environ.get('TRUSTED_PROXY_IPS', '127.0.0.1').strip()
    if '*' in proxy_ips:
        raise SystemExit('TRUSTED_PROXY_IPS cần chỉ rõ proxy tin cậy, không dùng wildcard.')
    uvicorn.run(app, host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', '3001')),
                proxy_headers=True, forwarded_allow_ips=proxy_ips)
if __name__ == '__main__':
    main()
