"""How long each teammate actually worked in the current run (LLM calls and web search only)."""
import threading
import time
from contextlib import contextmanager

from .coordinator import NODE_AGENTS

AGENTS = {**{node: agent for node, (agent, _) in NODE_AGENTS.items()},
          'research-answer': 'research', 'web-search': 'research',
          'research-relevance': 'curator', 'supervisor': 'supervisor'}


def now_ms():
    return round(time.time() * 1000)


class RunTimer:
    """Collects [agent, startMs, endMs] spans on the article; a new activity starts from zero."""

    def __init__(self, article):
        self.article = article
        self.lock = threading.RLock()
        self.active = {}

    def _current(self):
        run = self.article.get('activityId') or ''
        timing = self.article.get('agentTiming')
        if not timing or timing.get('runId') != run:
            timing = self.article['agentTiming'] = {'runId': run, 'spans': []}
        return timing

    def add(self, node, start, end):
        if node in AGENTS:
            with self.lock:
                self._current()['spans'].append([AGENTS[node], start, end])

    @contextmanager
    def busy(self, node):
        if node not in AGENTS:
            yield
            return
        key, start = object(), now_ms()
        with self.lock:
            self._current()
            self.active[key] = [AGENTS[node], start]
        try:
            yield
        finally:
            with self.lock:
                self.active.pop(key, None)
            self.add(node, start, now_ms())

    def snapshot(self):
        with self.lock:
            timing = self.article.get('agentTiming')
            if not timing or timing.get('runId') != (self.article.get('activityId') or ''):
                return None
            return {'runId': timing['runId'], 'spans': list(timing['spans']), 'active': list(self.active.values())}
