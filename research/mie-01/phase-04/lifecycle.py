"""Offline, controlled lifecycle checks. No sockets or real-time delays."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from planner import digest, fixture, plan
from store import Store


def run(case):
    with TemporaryDirectory() as folder:
        objects, manifest = fixture()
        cap = len(objects['0']) if case == 'capacity' else 2**21
        store = Store(folder, objects, manifest, cap=cap)
        path = Path(folder)

        def request(rid, session='A', obj='0', **kw):
            return store.subscribe(session, rid, obj, **kw)

        if case == 'single_flight':
            gate = Barrier(8)

            def issue(n):
                gate.wait(timeout=10)
                return request(str(n))

            with ThreadPoolExecutor(max_workers=8) as pool:
                tickets = list(pool.map(issue, range(8)))
            assert len({x['id'] for x in tickets}) == 8
            assert len({x['key'] for x in tickets}) == 1
            store.drain()
            assert all(store.read(t) == objects['0'] for t in tickets)
            assert store.stats['started'] == 1 and store.stats['merged'] == 7
            # The first subscriber is intentionally nondeterministic.
            return dict(stats=store.stats, ticket_ids=sorted(t['id'] for t in tickets),
                        states=sorted(t['state'] for t in tickets), digest=tickets[0]['sha256'])
        if case == 'isolation':
            a,b,c = request('1'),request('1','B'),request('2',policy='p2')
            assert len({t['key'] for t in (a,b,c)}) == 3
            store.cancel(a)
            store.drain()
            assert a['state'] == 'cancelled' and store.read(b) == store.read(c) == objects['0']
            assert request('3','B')['via'] == 'published'
        elif case in ('one_cancel','last_cancel'):
            a,b = request('1'),request('2')
            store.tick(a['key'])
            assert store.cancel(a) and not store.cancel(a)
            assert a['state'] == 'cancelled' and b['state'] == 'pending'
            if case == 'last_cancel':
                assert store.cancel(b)
                store.tick(b['key'])
                assert not store.jobs and not store.published
                assert b['state'] == 'cancelled' and not list(path.iterdir())
            else:
                store.drain()
                assert store.read(b) == objects['0'] and 'sha256' not in a
                assert not store.cancel(b)
        elif case == 'capacity':
            a = request('1')
            assert request('2',obj='2')['state'] == 'capacity'
            store.cancel(a)
            b = request('3',obj='2')
            store.drain()
            assert store.read(b) == objects['2'] and store.stats['peak_reserved'] == cap
            assert request('4')['state'] == 'capacity'
        elif case == 'atomic':
            a = request('1')
            key = a['key']
            partial, final = path/(key+'.part'), path/(key+'.ready')
            while a['state'] == 'pending':
                assert not final.exists() and partial.exists() and 'sha256' not in a
                inode = partial.stat().st_ino
                store.tick(key)
            assert not partial.exists() and final.stat().st_ino == inode
            assert store.read(a) == objects['0']
        elif case == 'integrity':
            # A synthetic upstream check reports a failed checksum. Real SHA is checked independently.
            a = request('1',obj='3')
            store.tick(a['key'],integrity_ok=False)
            assert a['state'] == 'integrity_failed' and 'sha256' not in a
            assert not list(path.iterdir())
        elif case == 'timeout':
            a = request('1',ttl=2)
            store.tick(a['key'])
            store.tick(a['key'],transient=True)
            store.drain()
            assert a['state'] == 'timeout' and store.stats['bytes'] == 4096
            assert not list(path.iterdir())
        elif case == 'retry_limit':
            a = request('1')
            for _ in range(3):
                store.tick(a['key'], transient=True)
            assert a['state'] == 'retry_exhausted' and store.stats['retries'] == 2
            assert store.stats['transfers'] == 3 and not list(path.iterdir())
        elif case in ('resume','new_revision','lost_prefix'):
            a = request('1')
            store.tick(a['key'])
            store.tick(a['key'],transient=True)
            if case == 'new_revision':
                store.revision = 'synth-2'
            if case == 'lost_prefix':
                # Reproduce a local checkpoint not fully written before an interruption.
                with store.jobs[a['key']]['file'].open('r+b') as f:
                    f.truncate(2048)
            store.drain()
            if case == 'resume':
                assert store.read(a) == objects['0']
                assert store.stats['bytes'] == len(objects['0']) and store.stats['transfers'] == 2
                assert store.events[1] == dict(event='resume_verified',offset=4096)
            else:
                assert a['state'] == ('source_changed' if case == 'new_revision' else 'prefix_failed')
                assert not list(path.iterdir()) and store.stats['bytes'] == 4096
        elif case == 'approved_full':
            blocked = plan('joint','zh',manifest,'container_only')
            assert not blocked['fetch'] and store.stats['started'] == 0
            accepted = plan('joint','zh',manifest,'container_only',True)
            assert accepted['fetch'] == ['full']
            a = request('1',obj=accepted['fetch'][0],policy='explicit-full')
            store.drain()
            assert digest(store.read(a)) == manifest['source']
        else:
            raise ValueError(case)
        return store.receipt()


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    cases = ('single_flight','isolation','one_cancel','last_cancel','capacity','atomic',
             'integrity','timeout','retry_limit','resume','new_revision','lost_prefix','approved_full')
    print(json.dumps({name:run(name) for name in cases},sort_keys=True,indent=2))
