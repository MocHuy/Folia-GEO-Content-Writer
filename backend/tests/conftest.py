import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import pytest


@pytest.fixture
def provider_clock(monkeypatch):
    """Advance cooldown time in retry tests without waiting on wall time."""
    clock, waits = [100.0], []
    def sleep(seconds):
        waits.append(seconds)
        clock[0] += seconds
    monkeypatch.setattr('backend.llm.client.time.monotonic', lambda: clock[0])
    monkeypatch.setattr('backend.llm.client.time.sleep', sleep)
    return waits


@pytest.fixture(autouse=True)
def offline_page_fetches(monkeypatch):
    """Tests may use stub transports, never silently crawl public websites."""
    from backend.domains.knowledge.research_fetch import PageFetcher
    from backend.contracts.llm_contracts import ProviderError
    original = PageFetcher._get

    def offline(self, url, deadline):
        if self.transport is None:
            raise ProviderError('offline_test', 'Live page fetching is disabled in tests.')
        return original(self, url, deadline)

    monkeypatch.setattr(PageFetcher, '_get', offline)
