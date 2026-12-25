"""Slow down password guessing and bulk signup.

Counts are kept in this process: they are lost on restart, and each worker process has
its own. Behind a reverse proxy every client may show the proxy's address.
"""

import threading
import time
from collections import OrderedDict

MAX_KEYS = 10_000  # the oldest is forgotten first


class Window:
    """At most ``limit`` events per key within ``seconds``. Safe to share between threads."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self._events: "OrderedDict[str, list]" = OrderedDict()
        self._lock = threading.Lock()

    def _recent(self, key: str) -> list:
        since = time.monotonic() - self.seconds
        return [at for at in self._events.get(key, ()) if at > since]

    def take(self, key: str) -> bool:
        """Count one event, or say that there is no room. One step, so that events at the
        same moment cannot all find the last place free."""
        with self._lock:
            recent = self._recent(key)
            if len(recent) >= self.limit:
                return False
            self._events[key] = recent + [time.monotonic()]
            self._events.move_to_end(key)
            while len(self._events) > MAX_KEYS:
                self._events.popitem(last=False)
            return True

    def give_back(self, key: str) -> None:
        """Take back the latest event: it did not count after all."""
        with self._lock:
            if self._events.get(key):
                self._events[key].pop()
            if not self._events.get(key):  # an empty one would push out somebody else's count
                self._events.pop(key, None)

    def forget(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
