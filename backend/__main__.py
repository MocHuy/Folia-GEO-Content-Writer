"""Explicit runtime entry point; this is the only module that loads .env."""
import os
import uvicorn
from dotenv import load_dotenv
from .app import create_app
from .account_email import gmail_sender
from .provider import configured_client
from .wordpress import WordPressConfig
from .research import ResearchService
from .research_fetch import DEFAULT_DOMAINS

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
        redirect_uri=os.environ.get('WORDPRESS_REDIRECT_URI', 'http://localhost:5173/api/wordpress/callback').strip(),
        publish_site_id=os.environ.get('WORDPRESS_PUBLISH_SITE_ID', '').strip(),
        publish_site_url=os.environ.get('WORDPRESS_PUBLISH_SITE_URL', '').strip(),
        allow_fixture_publish=os.environ.get('WORDPRESS_ALLOW_FIXTURE_PUBLISH', '').strip().lower() == 'true',
    )
    research = ResearchService(os.environ.get('TAVILY_API_KEY', ''))
    from .domains.knowledge.discovery import SafeBrowsing
    research.safety = SafeBrowsing(os.environ.get('GOOGLE_SAFE_BROWSING_API_KEY', ''))
    from .embedding_provider import UpstageEmbeddings
    from .web_security import WebSecurity
    upstage_key = os.environ.get('UPSTAGE_API_KEY', '').strip()
    app = create_app(database_url, client, wordpress_config=wordpress, research_client=research,
                     embedding_factory=(lambda: UpstageEmbeddings(upstage_key)) if upstage_key else None,
                     web_security=WebSecurity.from_env(os.environ))
    app.state.auth.send_mail = gmail_sender(os.environ)
    app.state.auth.public_url = os.environ.get("FOLIA_PUBLIC_URL", "http://localhost:5174").rstrip("/")
    proxy_ips = os.environ.get('TRUSTED_PROXY_IPS', '127.0.0.1').strip()
    if '*' in proxy_ips:
        raise SystemExit('TRUSTED_PROXY_IPS cần chỉ rõ proxy tin cậy, không dùng wildcard.')
    uvicorn.run(app, host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', '3001')),
                proxy_headers=True, forwarded_allow_ips=proxy_ips)
if __name__ == '__main__':
    main()
