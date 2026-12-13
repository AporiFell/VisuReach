"""A serialized local file publisher. Time advances only on explicit scheduler ticks."""
from pathlib import Path
from threading import RLock
import os

from planner import digest, encode


class Store:
    def __init__(self, folder, objects, manifest, shared=True, cap=2**21):
        self.dir = Path(folder)
        self.objects = objects
        self.source = manifest['source']
        self.revision = manifest['revision']
        self.catalog = digest(encode(manifest))
        self.shared, self.cap = shared, cap
        self.lock = RLock()
        self.jobs, self.published, self.tickets = {}, {}, {}
        self.stats = dict(started=0, merged=0, hits=0, bytes=0, peak_stage=0,
                          peak_reserved=0, committed_bytes=0, retries=0, transfers=0)
        self.events = []

    def subscribe(self, session, rid, obj, policy='p1', ttl=200):
        with self.lock:
            ident = digest(encode([session, rid, obj]))
            assert ident not in self.tickets
            expected = digest(self.objects[obj])
            key = digest(encode([session, policy, self.source, self.revision, self.catalog,
                                 obj, expected, 'record-v1', None if self.shared else rid]))
            ticket = dict(id=ident, session=session, request=rid, object=obj, key=key, state='pending')
            self.tickets[ident] = ticket
            if key in self.published:
                assert digest(self.published[key].read_bytes()) == expected
                self.stats['hits'] += 1
                ticket.update(state='ready', sha256=expected, via='published')
            elif key in self.jobs:
                self.jobs[key]['subs'].append(ident)
                self.stats['merged'] += 1
                ticket.update(via='joined')
            else:
                size = len(self.objects[obj])
                reserved = sum(j['size'] for j in self.jobs.values())+self.stats['committed_bytes']
                if reserved+size > self.cap:
                    ticket.update(state='capacity')
                    return ticket
                partial = self.dir/(key+'.part')
                partial.touch(exist_ok=False)
                self.jobs[key] = dict(file=partial, size=size, subs=[ident], obj=obj, offset=0,
                                      expected=expected, revision=self.revision, retries=0, ttl=ttl,
                                      prefix=digest(b''), resume=False)
                self.stats['peak_reserved'] = max(self.stats['peak_reserved'], reserved+size)
                self.stats['started'] += 1
                self.stats['transfers'] += 1
                ticket.update(via='started')
            return ticket

    def _end(self, key, state):
        j = self.jobs.pop(key)
        j['file'].unlink(missing_ok=True)
        for token in j['subs']:
            self.tickets[token]['state'] = state
        self.events.append(dict(event=state, offset=j['offset']))

    def cancel(self, ticket):
        with self.lock:
            if ticket['state'] != 'pending':
                return False
            key = ticket['key']
            subs = self.jobs[key]['subs']
            subs.remove(ticket['id'])
            ticket['state'] = 'cancelled'
            if not subs:
                self._end(key, 'last_cancel')
            return True

    def tick(self, key, transient=False, integrity_ok=True):
        with self.lock:
            if key not in self.jobs:
                return
            j = self.jobs[key]
            if j['ttl'] <= 0:
                return self._end(key, 'timeout')
            j['ttl'] -= 1
            path = j['file']
            data = self.objects[j['obj']]
            if j['revision'] != self.revision or digest(data) != j['expected']:
                return self._end(key, 'source_changed')
            if j['resume']:
                if path.stat().st_size != j['offset'] or digest(path.read_bytes()) != j['prefix']:
                    return self._end(key, 'prefix_failed')
                j['resume'] = False
                self.stats['transfers'] += 1
                self.events.append(dict(event='resume_verified', offset=j['offset']))
            if transient:
                if j['retries'] >= 2:
                    return self._end(key, 'retry_exhausted')
                j['retries'] += 1
                self.stats['retries'] += 1
                j['resume'] = True
                self.events.append(dict(event='interrupted', offset=j['offset']))
                return
            chunk = data[j['offset']:j['offset']+4096]
            with path.open('ab') as fh:
                fh.write(chunk)
                fh.flush()
                if j['offset'] + len(chunk) == j['size']:
                    os.fsync(fh.fileno())
            self.stats['bytes'] += len(chunk)
            j['offset'] += len(chunk)
            j['prefix'] = digest(data[:j['offset']])
            staged = sum(p.stat().st_size for p in self.dir.glob('*.part'))
            self.stats['peak_stage'] = max(self.stats['peak_stage'], staged)
            assert staged+self.stats['committed_bytes'] <= self.cap
            if j['offset'] != j['size']:
                return
            valid = path.stat().st_size == j['size'] and digest(path.read_bytes()) == j['expected']
            if not valid or not integrity_ok:
                return self._end(key, 'integrity_failed')
            dest = self.dir/(key+'.ready')
            assert not dest.exists()
            os.replace(path, dest)
            assert digest(dest.read_bytes()) == j['expected']
            self.published[key] = dest
            self.stats['committed_bytes'] += j['size']
            for token in j['subs']:
                self.tickets[token].update(sha256=j['expected'])
            self._end(key, 'ready')

    def drain(self):
        while self.jobs:
            for key in list(self.jobs):
                self.tick(key)
        assert not list(self.dir.glob('*.part'))

    def read(self, ticket):
        with self.lock:
            assert ticket['state'] == 'ready'
            result = self.published[ticket['key']].read_bytes()
            assert digest(result) == ticket['sha256']
            return result

    def receipt(self):
        assert not self.jobs and not list(self.dir.glob('*.part'))
        return dict(stats=self.stats, tickets=list(self.tickets.values()), events=self.events)
