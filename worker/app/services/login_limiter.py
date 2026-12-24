import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

WINDOW_SECONDS = 900
MAX_FAILURES_PER_CLIENT = 5
MAX_FAILURES_GLOBAL = 30


@dataclass
class LoginLimiter:
    clock: Callable[[], float] = time.monotonic
    _failures: list[tuple[float, str]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _wait(self, times: list[float], limit: int) -> int:
        if len(times) < limit:
            return 0
        return max(1, math.ceil(times[-limit] + WINDOW_SECONDS - self.clock()))

    def retry_after(self, client: str, skip_global: bool) -> int:
        with self._lock:
            cutoff = self.clock() - WINDOW_SECONDS
            self._failures = [entry for entry in self._failures if entry[0] > cutoff]
            own = self._wait([at for at, who in self._failures if who == client], MAX_FAILURES_PER_CLIENT)
            shared = 0 if skip_global else self._wait([at for at, _ in self._failures], MAX_FAILURES_GLOBAL)
            return max(own, shared)

    def record_failure(self, client: str) -> None:
        with self._lock:
            self._failures.append((self.clock(), client))

    def clear(self, client: str) -> None:
        with self._lock:
            self._failures = [entry for entry in self._failures if entry[1] != client]


login_limiter = LoginLimiter()
