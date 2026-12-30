"""Cap on requests that use paid model or search calls, shared by all visitors."""
import time
from collections import deque
from threading import Lock

from app.core.config import get_settings

MINUTE, DAY = 60, 24 * 60 * 60


class RequestLimit:
    """Counts allowed requests in memory. A restart of the server starts the count again."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._times: deque[float] = deque()
        self._lock = Lock()

    def allow(self, per_minute: int, per_day: int) -> bool:
        with self._lock:
            now = self._clock()
            while self._times and now - self._times[0] >= DAY:
                self._times.popleft()
            recent = sum(now - t < MINUTE for t in self._times)
            if recent >= per_minute or len(self._times) >= per_day:
                return False
            self._times.append(now)
            return True


_paid = RequestLimit()


def allow_paid_request() -> bool:
    settings = get_settings()
    return _paid.allow(settings.paid_requests_per_minute, settings.paid_requests_per_day)
