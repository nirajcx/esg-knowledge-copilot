"""Single-process demo limits. Replace with shared counters before adding API replicas."""

import time
from collections import Counter
from threading import Lock

from fastapi import HTTPException


class RequestLimits:
    def __init__(self):
        self.lock = Lock()
        self.window = 0
        self.counts = Counter()

    def check(self, scope: str, identity: object, maximum: int):
        with self.lock:
            now = int(time.monotonic())
            if self.window != now // 60:
                self.window = now // 60
                self.counts.clear()
            key = (scope, identity)
            if self.counts[key] >= maximum:
                raise HTTPException(
                    429, "Request limit reached", headers={"Retry-After": str(60 - now % 60)}
                )
            self.counts[key] += 1
