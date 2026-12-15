"""circuit-0 reference. Exactly one arm and one public observation on stdin.
No generator, oracle, corpus, path, learned parameters or result-dependent state.
"""
import hashlib
import json
import re
import sys
import time

ROLES = ('contact_0', 'contact_1', 'route', 'before', 'after')
RIVALS = ('port_0', 'port_1', 'external')
ARMS = {
    'basic': '', 'objects': 'O', 'hypotheses': 'H', 'multiscale': 'M',
    'joint': 'J', 'combined': 'OHMJ',
    'minus_objects': 'HMJ', 'minus_hypotheses': 'OMJ',
    'minus_multiscale': 'OHJ', 'minus_joint': 'OHM',
    'extent': 'E',  # Simple one-line measurement control, no scale bank.
}
N, W, H = 48, 176, 112


def rgb(s):
    return bytes.fromhex(s.strip('#'))


STRIP, SLASH, MASK = map(rgb, ('414d63', '181818', '676767'))
STROBES = (rgb('f0a2ff'), rgb('6bb7fa'))
LAMP = (rgb('172531'), rgb('f3fc7d'))
PULSE = (rgb('ffffff'), rgb('a0a7b1'))


class Scan:
    """Count logical source-pixel inspections (including repeated reads)."""
    def __init__(self, image):
        self.image = image
        self.reads = 0

    def run(self, x, y, width):
        if not (0 <= x < x+width <= W and 0 <= y < H):
            return b''
        self.reads += width
        offset = 3*(y*W+x)
        return self.image[offset:offset+3*width].tobytes()

    def at(self, x, y):
        return self.run(x, y, 1)

    def anchors(self, episode, ports, route_colors, slots):
        if self.run(4, 100, 168) != episode*168:
            return
        # Red-channel proposal field; only exact RGB probes can nominate.
        # No uncharged source reread: subsequent regex passes use the field.
        red = self.image[::3].tobytes()
        self.reads += W*H
        if any(i < 2 for i in slots):
            for m in re.finditer(rb'([\xff\xa0])\1{5,}', red):
                y, x = divmod(m.start(), W)
                key = self.at(x, y-1)
                if key in ports and ports.index(key) in slots:
                    col = self.at(x, y)
                    if col in PULSE and self.run(x, y, 6) == col*6:
                        yield ports.index(key), x, y-1, col
        if 2 in slots:
            keys = re.escape(bytes(c[0] for c in route_colors))
            for m in re.finditer(rb'(['+keys+rb'])\1{5,}|\x18\x67{5,}', red):
                y, x = divmod(m.start(), W)
                if self.at(x, y-1) != STRIP:
                    continue
                col = self.at(x, y)
                # Reject skinny port fascia. A mask remains a localization target.
                if col in route_colors and self.run(x, y, 6) == col*6 and self.at(x, y+4) == col:
                    yield 2, x, y, col
                elif col == SLASH and self.run(x+1, y, 5) == MASK*5:
                    yield 2, x, y, col
        for i in (3, 4):
            if i in slots:
                col = STROBES[i-3]
                for m in re.finditer(re.escape(col[:1]*2), red):
                    y, x = divmod(m.start(), W)
                    if (self.run(x, y, 2) == self.run(x, y+1, 2) == col*2
                            and self.at(x+2, y) in LAMP):
                        yield i, x, y, col

    def fit(self, i, x, y, col, modes):
        # Top-left ordinate comes from the native pulse. Fixed window is
        # the midpoint scale. M tests center/edge support at three scales.
        if not ('M' in modes or 'E' in modes):
            return 10, None
        yi = y + int(i < 2)
        fill = self.at(x+2, yi) if i > 2 else MASK if col == SLASH else col
        if 'E' in modes:
            width = 3
            while width < 20 and self.at(x+width, yi) == fill:
                width += 1
            return width, None
        tested = []
        for width in (10, 6, 14):
            # Right and bottom transitions to neutral sprite border.
            ok = (self.at(x+width-1, yi) == fill and self.at(x+width, yi) == STRIP
                  and self.at(x+2, y+width-1) == fill and self.at(x+2, y+width) == STRIP)
            tested.append([width, ok])
        sizes = [width for width, ok in tested if ok]
        return (sizes[0] if len(sizes) == 1 else 10), tested


def choose(pool, modes, route_colors):
    # No timing prior. Tie rule is original integer PTS, x, y, slot.
    ordered = sorted(pool, key=lambda c: (c['pts'], *c['native_xywh'][:2], c['slot']))
    by_slot = {r: [c for c in ordered if c['slot'] == r] for r in ROLES}
    if 'O' in modes:
        # Reserve distinct physical samples for both competing ports before
        # assigning remaining roles. No learned identity or forced merge.
        a, b = (by_slot[r] for r in ROLES[:2])
        pair = next(((u, v) for u in a for v in b
                     if (u['pts'], u['native_xywh']) != (v['pts'], v['native_xywh'])), None)
        if pair:
            for c in pair:
                by_slot[c['slot']].remove(c)
                by_slot[c['slot']].insert(0, c)
    if 'H' in modes:
        # Three rival route models predict three different visible swatches.
        # Other roles do not guarantee any pair separates. Mask = no separation.
        for c in ordered:
            c['tests'] = dict(zip(RIVALS, route_colors)) if c['slot'] == 'route' else None
            c['pairs'] = 3 if c['tests'] and c['cue'] in route_colors else 0
        for values in by_slot.values():
            values.sort(key=lambda c: -c['pairs'])
    chosen = [values[0] for values in by_slot.values() if values]
    spare = [c for values in by_slot.values() for c in values[1:]]
    if 'H' in modes:
        spare.sort(key=lambda c: -c['pairs'])
    chosen += spare[:6-len(chosen)]
    if 'H' in modes:
        chosen.sort(key=lambda c: -c['pairs'])
    return chosen


def locate(obs, raw, arm):
    modes = ARMS[arm]
    q = obs['query']
    episode = rgb(q['episode_key'])
    colors = q['port_keys'] + [q['external_key']]
    keys = list(map(rgb, colors))
    groups = [range(5)] if 'J' in modes else [(k,) for k in range(5)]
    pool, reads = [], 0
    view = memoryview(raw)
    for t, pts in enumerate(obs['pts']):
        scan = Scan(view[3*W*H*t:3*W*H*(t+1)])
        for group in groups:
            for i, x, y, col in scan.anchors(episode, keys[:2], keys, group):
                side, tests = scan.fit(i, x, y, col, modes)
                if x+side <= W and y+side <= H:
                    pool.append(dict(slot=ROLES[i], pts=pts, native_xywh=[x, y, side, side],
                                     cue='#'+col.hex(), tested=tests))
        reads += scan.reads
    chosen = choose(pool, modes, colors)
    return dict(proposal_only=True, source_sha256=obs['source_sha256'],
                time_base=obs['time_base'], stream='single-rgb24',
                query_sha256=hashlib.sha256(json.dumps(q, sort_keys=True,
                    separators=(',', ':')).encode()).hexdigest(),
                candidates=chosen, remaining=RIVALS, reads=reads,
                pending=[r for r in ROLES if not any(c['slot'] == r for c in chosen)])


if __name__ == '__main__':
    meta = json.loads(sys.stdin.buffer.readline())
    pixels = sys.stdin.buffer.read()
    cpu, wall = time.process_time_ns(), time.perf_counter_ns()
    result = locate(meta, pixels, sys.argv[1])
    result.update(wall_ns=time.perf_counter_ns()-wall, cpu_ns=time.process_time_ns()-cpu,
                  worker_cpu_ns=time.process_time_ns(),
                  peak_kib=next(int(line.split()[1]) for line in open("/proc/self/status")
                                if line.startswith("VmHWM:")))
    print(json.dumps(result, separators=(',', ':')))
