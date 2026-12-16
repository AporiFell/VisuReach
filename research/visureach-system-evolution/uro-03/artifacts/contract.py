"""URO-03: serial, task-private, immutable, byte-budgeted intermediates.

Trusted adapters supply complete identities and a live owner predicate. A key
does NOT grant access. No automatic casting, hashing of grants or TTL renewal.
"""
from collections import Counter, OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from time import monotonic_ns


def _need(test, message):
    if not test:
        raise ValueError(message)


def _exact(x):
    return type(x) in (str, bytes, int) or (type(x) is tuple and bool(x)
                                            and all(_exact(y) for y in x))


def _charge(x):
    # Deterministic logical metadata budget, NOT Python allocator accounting.
    # Includes a type/length charge per node and all ordered addresses.
    if type(x) is tuple:
        return 16 + sum(_charge(v) for v in x)
    if type(x) is int:
        return 16 + (x.bit_length()+7)//8
    return 16 + len(x if type(x) is bytes else x.encode("utf8"))


def _text(x):
    return type(x) is str and bool(x.strip())


@dataclass(frozen=True)
class Identity:
    kind: str
    source: tuple  # content/revision/file binding, stream and clock
    support: tuple  # ordered input addresses or exact ordered input tokens
    recipe: tuple   # consumer-independent computation including numeric conditions

    def __post_init__(self):
        _need(_text(self.kind) and all(type(x) is tuple and _exact(x) for x in
              (self.source, self.support, self.recipe)), "incomplete or ambiguous identity")


@dataclass(frozen=True)
class CacheKey:
    identity: Identity
    schema: str     # caller's exact reuse / storage compatibility domain

    def __post_init__(self):
        _need(type(self.identity) is Identity and _text(self.schema), "invalid key")


@dataclass(frozen=True)
class Scope:
    task: str
    grant: str      # opaque grant label, NOT a credential
    source: tuple

    def __post_init__(self):
        _need(_text(self.task) and _text(self.grant) and type(self.source) is tuple
              and _exact(self.source), "invalid scope")


@dataclass(frozen=True)
class _Entry:
    created_ns: int
    expires_ns: int
    producer: str
    planes: tuple
    size: int
    metadata: int


class Store:
    """Single serialized owner; bytes retained, not RSS or peak workspace.

    Pins last until the borrow context ends. Closing/invalidating retires
    outstanding pins (no new borrowing), reclaiming them on last release.
    Already borrowed bytes cannot be revoked; recheck before every handoff.
    """
    def __init__(self, scope, cap_bytes, valid, ttl_ns=300_000_000_000, *, now=monotonic_ns,
                 metadata_cap=64<<20, event_cap=256):
        _need(type(scope) is Scope and type(cap_bytes) is int and cap_bytes >= 0
              and callable(valid) and type(ttl_ns) is int and ttl_ns > 0, "invalid store")
        _need(all(type(n) is int and n >= 0 for n in (metadata_cap, event_cap)), "bad accounting cap")
        self.metadata_cap, self.metadata, self.event_cap = metadata_cap, 0, event_cap
        self.scope, self.capacity, self._valid = scope, cap_bytes, valid
        self.ttl_ns, self._now = ttl_ns, now
        self.closed, self.payload = False, 0
        self._entries, self._retired = OrderedDict(), set()
        self.pins, self.stats, self.events = Counter(), Counter(), []

    def _guard(self, scope, key):
        _need(not self.closed, "closed store")
        _need(type(scope) is Scope and scope == self.scope and type(key) is CacheKey
              and key.identity.source == self.scope.source, "scope or source denied")
        try:
            ok = self._valid() is True
        except BaseException:
            self.close()
            raise
        if not ok:
            self.close()
            raise ValueError("inactive or denied")
        now = self._now()
        for k, v in list(self._entries.items()):
            if now >= v.expires_ns and k not in self._retired:
                self._drop(k, "expired")
        return now

    def _drop(self, key, reason):
        self.stats[reason] += 1
        if self.pins[key]:
            self._retired.add(key)
        else:
            self._retired.discard(key)
            entry = self._entries.pop(key)
            self.payload -= entry.size
            self.metadata -= entry.metadata

    def invalidate(self):
        self.stats["invalidations"] += 1
        for k in list(self._entries):
            if k not in self._retired:
                self._drop(k, "invalidated_entries")

    def close(self):
        if not self.closed:
            self.closed = True
            self.invalidate()

    def put(self, scope, key, planes, producer):
        now = self._guard(scope, key)
        _need(_text(producer) and type(planes) is tuple and planes
              and all(type(p) is bytes and p for p in planes), "immutable bytes required")
        if key in self._retired:
            self.stats["busy_bypass"] += 1
            return False
        if key in self._entries:
            if self._entries[key].planes != planes:
                self.invalidate()
                raise ValueError("same identity but unequal bytes")
            self.stats["duplicate"] += 1
            return False
        size = sum(map(len, planes))
        ident = key.identity
        meta = _charge((ident.kind, ident.source, ident.support, ident.recipe, key.schema, producer)) + 16*len(planes)
        if size > self.capacity or meta > self.metadata_cap:
            self.stats["oversize"] += 1
            return False
        if (sum(self._entries[k].size for k in self.pins) + size > self.capacity
                or sum(self._entries[k].metadata for k in self.pins) + meta > self.metadata_cap):
            self.stats["busy_bypass"] += 1
            return False
        while self.payload + size > self.capacity or self.metadata + meta > self.metadata_cap:
            self._drop(next(k for k in self._entries if not self.pins[k]), "evictions")
        self._entries[key] = _Entry(now, now+self.ttl_ns, producer, planes, size, meta)
        self.metadata += meta
        self.stats["peak_metadata_charge"] = max(self.stats["peak_metadata_charge"], self.metadata)
        self.payload += size
        self.stats["publish"] += 1
        self.stats["peak_retained"] = max(self.stats["peak_retained"], self.payload)
        return True

    @contextmanager
    def borrow(self, scope, key, consumer):
        _need(_text(consumer), "consumer required")
        self._guard(scope, key)
        entry = self._entries.get(key)
        if entry is None or key in self._retired:
            self.stats["misses"] += 1
            yield None
            return
        self._entries.move_to_end(key)
        self.pins[key] += 1
        self.stats["hits"] += 1
        self.stats["hit_bytes"] += entry.size
        if len(self.events) < self.event_cap and max(map(len,(entry.producer,consumer,key.identity.kind))) <= 128:
            self.events.append((entry.producer, consumer, key.identity.kind, len(entry.planes), entry.size))
        else:
            self.stats["dropped_events"] += 1
        try:
            yield entry.planes
        finally:
            self.pins[key] -= 1
            self.stats["releases"] += 1
            if self.pins[key] == 0:
                del self.pins[key]
                if key in self._retired:
                    self._drop(key, "reclaimed_after_release")
