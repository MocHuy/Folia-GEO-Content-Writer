"""Explicit runtime entry point; this is the only module that loads .env."""
import os
from pathlib import Path
import uvicorn
from dotenv import load_dotenv
from .app import create_app
from .provider import configured_client
from .wordpress import WordPressConfig
from .research import ResearchService
from .research_fetch import DEFAULT_DOMAINS

def main():
    load_dotenv(override=True)
    client = configured_client(os.environ)
    wordpress = WordPressConfig(
        client_id=os.environ.get('WORDPRESS_CLIENT_ID', '').strip(),
        client_secret=os.environ.get('WORDPRESS_CLIENT_SECRET', '').strip(),
        redirect_uri=os.environ.get('WORDPRESS_REDIRECT_URI', 'http://localhost:5173/api/wordpress/callback').strip(),
        publish_site_id=os.environ.get('WORDPRESS_PUBLISH_SITE_ID', '').strip(),
        publish_site_url=os.environ.get('WORDPRESS_PUBLISH_SITE_URL', '').strip(),
        allow_fixture_publish=os.environ.get('WORDPRESS_ALLOW_FIXTURE_PUBLISH', '').strip().lower() == 'true',
    )
    data_file = os.environ.get('DATA_FILE', '.local/workspace.sqlite3')
    research = ResearchService(os.environ.get('TAVILY_API_KEY', ''),
        domains=os.environ.get('RESEARCH_ALLOWED_DOMAINS', ','.join(DEFAULT_DOMAINS)).split(','),
        cache_path=Path(data_file).parent / 'research-cache.json',
        tiers=os.environ.get('RESEARCH_DOMAIN_TIERS'))
    from .embedding_provider import UpstageEmbeddings
    upstage_key = os.environ.get('UPSTAGE_API_KEY', '').strip()
    app = create_app(data_file, client, wordpress_config=wordpress, research_client=research,
                     embedding_factory=(lambda: UpstageEmbeddings(upstage_key)) if upstage_key else None)
    uvicorn.run(app, host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', '3001')))
if __name__ == '__main__':
    main()
