"""Keeps a short lease alive while one long model call is running.

A live worker renews its lease from a side thread; a killed one stops renewing, so another
worker can take over within the lease instead of waiting out the longest possible call.
"""
import threading
import time


class Heartbeat:
    def __init__(self, renew, every, limit):
        """renew() returns False once the lease belongs to someone else. limit stops a stuck call from holding it for ever."""
        self.renew, self.every, self.limit = renew, every, limit
        self.stop, self.thread = threading.Event(), threading.Thread(target=self.run, name="lease-heartbeat", daemon=True)

    def run(self):
        started = time.monotonic()
        while not self.stop.wait(self.every) and time.monotonic() - started < self.limit:
            try:
                if not self.renew():
                    return
            except Exception:
                continue  # A busy database is retried on the next beat; the owner check still guards every write.

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=2)
