"""FIFO request-credit manager for an explicitly bounded research workload.

A reservation is not an OS limit or a prediction of total system memory.
A cancelled running task retains its credit until the worker exits.
"""
from collections import deque
from dataclasses import dataclass
from math import isfinite

MIB = 1 << 20


def relation_payload(width, height, clock_seconds):
    """Projected *additional* color/gray & spatial float32 photo payload.

    Uses the same window rule as pinned global EW. Not an automatic media
    reader. Supply already known support; no implied permission to use it.
    """
    if any(type(n) is not int or n < 1 for n in (width, height)):
        raise ValueError("invalid shape")
    windows = {}
    prior = None
    for s in clock_seconds:
        if type(s) not in (int, float) or not isfinite(s) or (prior is not None and s <= prior):
            raise ValueError("ambiguous clock")
        w = int(s // 30)
        windows[w] = windows.get(w, 0) + 1
        prior = s
    if not windows:
        raise ValueError("empty clock")
    area = 320 * max(8, round(320 * height / width))
    return area * (4 * sum(windows.values()) + 12 * max(windows.values()))


@dataclass(frozen=True)
class Job:
    task: str
    credit: int


class FIFO:
    """Single owner, finite batch, no backfill; caller supplies trusted costs."""
    def __init__(self, slots, budget):
        if any(type(n) is not int or n <= 0 for n in (slots, budget)):
            raise ValueError("invalid capacity")
        self.slots, self.budget = slots, budget
        self.live, self.state, self.wait = {}, {}, deque()
        self.peak, self.peak_slots = 0, 0

    @property
    def reserved(self):
        return sum(j.credit for j in self.live.values())

    def enqueue(self, job):
        key = job.task
        if not isinstance(key, str) or not key.strip() or key in self.state:
            raise ValueError("missing or duplicate task")
        if type(job.credit) is not int or job.credit < 1:
            raise ValueError("invalid credit")
        if job.credit > self.budget:
            self.state[key] = "REFUSED"
        else:
            self.wait.append(job)
            self.state[key] = "PENDING"
        return self.state[key]

    def cancel(self, key):
        if self.state[key] == "PENDING":
            self.wait = deque(j for j in self.wait if j.task != key)
            self.state[key] = "CANCELLED"
        elif self.state[key] == "ACTIVE":
            self.state[key] = "DRAINING"
        return self.state[key]

    def admit(self):
        if not self.wait or len(self.live) == self.slots:
            return None
        if self.wait[0].credit + self.reserved > self.budget:
            return None
        job = self.wait.popleft()
        self.live[job.task] = job
        self.state[job.task] = "ACTIVE"
        self.peak = max(self.peak, self.reserved)
        self.peak_slots = max(self.peak_slots, len(self.live))
        return job

    def reaped(self, key, *, success):
        """Call only once worker cleanup is complete (or launch failed)."""
        if key not in self.live or type(success) is not bool:
            raise ValueError("invalid completion")
        del self.live[key]
        self.state[key] = ("CANCELLED" if self.state[key] == "DRAINING" else
                           "COMPLETED" if success else "FAILED")
        return self.state[key]


class Backfill(FIFO):
    """Finite batches only. Bypass an unfit queue head once, then protect it."""
    def __init__(self, slots, budget, adaptive=False):
        super().__init__(slots,budget)
        self.adaptive = adaptive
        self.skipped = set()

    def choose(self, rss):
        if not self.wait or len(self.live) >= self.slots:
            return None
        if self.adaptive and self.live:
            # Fixed trial knee: wait for an observable worker footprint before
            # co-admission. Exit also unblocks, even if this floor is never hit.
            if rss < 160*MIB:
                return None
        head = self.wait[0].task
        for job in self.wait:
            if job.task != head and head in self.skipped:
                break
            if job.credit + self.reserved > self.budget:
                continue
            if self.live and self.adaptive and rss + job.credit > 480*MIB:
                continue
            if job.task != head:
                self.skipped.add(head)
                self.wait.remove(job)
                self.wait.appendleft(job)
            return super().admit()
        return None
