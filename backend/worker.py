"""Standalone Folia AI Worker process (`python -m backend.worker`).

Runs the durable PostgreSQL AI job queue, content calendars, visibility jobs,
and operation journal flushing in a separate process/container from the FastAPI web server.
"""

from __future__ import annotations

import logging
import os
import signal
import time

from dotenv import load_dotenv

from backend.app import create_app
from backend.domains.knowledge.discovery import SafeBrowsing
from backend.domains.knowledge.research import ResearchService
from backend.integrations.wordpress.connection import WordPressConfig
from backend.llm.embeddings import UpstageEmbeddings
from backend.llm.provider import configured_client
from backend.storage.pg_pool import close_all_pools

logger = logging.getLogger("folia.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    load_dotenv()
    from backend.domains.knowledge.retrieval.provider import warmup_local_embeddings

    warmup_local_embeddings()
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url.startswith(("postgresql://", "postgres://")):
        raise SystemExit("Thiết lập DATABASE_URL trỏ đến PostgreSQL trước khi chạy AI worker.")

    client = configured_client(os.environ)
    wordpress = WordPressConfig(
        client_id=os.environ.get("WORDPRESS_CLIENT_ID", "").strip(),
        client_secret=os.environ.get("WORDPRESS_CLIENT_SECRET", "").strip(),
        redirect_uri=os.environ.get("WORDPRESS_REDIRECT_URI", "http://localhost:5174/api/wordpress/callback").strip(),
        publish_site_id=os.environ.get("WORDPRESS_PUBLISH_SITE_ID", "").strip(),
        publish_site_url=os.environ.get("WORDPRESS_PUBLISH_SITE_URL", "").strip(),
        allow_fixture_publish=os.environ.get("WORDPRESS_ALLOW_FIXTURE_PUBLISH", "").strip().lower() == "true",
        embed_jsonld=os.environ.get("WORDPRESS_EMBED_JSONLD", "true").strip().lower() != "false",
        allow_any_site=os.environ.get("WORDPRESS_ALLOW_ANY_SITE", "true").strip().lower() != "false",
        credential_key=(
            os.environ.get("FOLIA_CREDENTIAL_KEY")
            or os.environ.get("WORDPRESS_CLIENT_SECRET")
            or os.environ.get("PGPASSWORD")
            or ""
        ).strip(),
    )
    from backend.llm.config import split_secret_keys

    research = ResearchService(
        os.environ.get("TAVILY_API_KEY", ""),
        fallback_keys=(os.environ.get("TAVILY_API_KEY_FALLBACK", ""), os.environ.get("TAVILY_API_KEYS", "")),
    )
    research.safety = SafeBrowsing(os.environ.get("GOOGLE_SAFE_BROWSING_API_KEY", ""))
    upstage_keys = split_secret_keys(
        os.environ.get("UPSTAGE_API_KEY", ""),
        os.environ.get("UPSTAGE_API_KEY_FALLBACK", ""),
        os.environ.get("UPSTAGE_API_KEYS", ""),
    )
    tick_seconds = float(os.environ.get("FOLIA_WORKER_TICK_SECONDS", "1.0"))

    app = create_app(
        database_url,
        client,
        tick_seconds=tick_seconds,
        wordpress_config=wordpress,
        research_client=research,
        embedding_factory=(lambda: UpstageEmbeddings(upstage_keys[0], fallback_keys=upstage_keys[1:])) if upstage_keys else None,
        seed_default_accounts=False,
        run_embedded_worker=False,
    )

    running = True

    def _stop(_sig, _frame):
        nonlocal running
        logger.info("Nhận tín hiệu dừng worker, hoàn tất vòng hiện tại...")
        running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    newsrooms = app.state.newsrooms
    services = app.state.newsroom_services
    journal = app.state.operations
    logger.info(
        "Folia AI Worker khởi động (max_concurrent=%s, max_per_user=%s).",
        app.state.ai_queue.max_concurrent,
        app.state.ai_queue.max_per_user,
    )

    try:
        services.purge_pending()
        services.restore_running_calendars()
        while running:
            try:
                app.state.ai_queue.reclaim_expired()
                app.state.tick(non_blocking=True)
                for nr_id, tenant in services.active_items():
                    if not running:
                        break
                    try:
                        services.run_background(
                            nr_id,
                            tenant,
                            tenant.tick,
                            newsroom_id=nr_id,
                            membership=newsrooms.membership,
                            non_blocking=True,
                        )
                        services.run_background(nr_id, tenant, tenant.visibility_jobs.step)
                    except Exception:
                        logger.exception("Worker tick lỗi tại tòa soạn %s", nr_id)
                journal.flush()
            except Exception:
                logger.exception("Lỗi vòng lặp chính của AI worker")
            time.sleep(tick_seconds)
    finally:
        journal.flush()
        close_all_pools()
        logger.info("Folia AI Worker đã dừng an toàn.")


if __name__ == "__main__":
    main()
