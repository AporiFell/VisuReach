"""Stricter, separate source readback. No locator, no latent-world labels."""
import hashlib
import json
import zlib


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def readback(path, obs, result):
    # Fresh open, new decompressor, rebinding from canonical metadata.
    # Do not consume cue predictions, search scores, tests or oracle.
    record = json.loads(path.read_bytes())
    raw = zlib.decompress(path.with_suffix('.rgb.z').read_bytes())
    core = {k: record[k] for k in ('shape', 'encoding', 'pts', 'time_base')}
    src = hashlib.sha256(json.dumps(core, sort_keys=True, separators=(',', ':')).encode()
                         + b'\n' + raw).hexdigest()
    if not (record == obs and src == path.stem == obs['source_sha256'] == result['source_sha256']
            and result['stream'] == 'single-rgb24' and result['time_base'] == record['time_base']
            and result['query_sha256'] == digest(record['query']) and result['proposal_only'] is True):
        raise ValueError('source, stream, clock, query or authority mismatch')
    q = record['query']
    all_routes = ['port_0', 'port_1', 'external']
    keys = q['port_keys'] + [q['external_key']]
    nread = 0

    def pixel(x, y):
        nonlocal nread
        nread += 1
        index = ((frame*112+y)*176+x)*3
        return '#'+raw[index:index+3].hex()

    routes = [c for c in result['candidates'] if c['slot'] == 'route']
    if len(routes) != 1:
        return all_routes, nread
    c, = routes
    x, y, w, h = c['native_xywh']
    if not (w == h and w in (6, 10, 14) and 0 < x < x+w < 176 and 0 < y < y+h < 112):
        return all_routes, nread
    frame = record['pts'].index(c['pts'])
    if not all(pixel(a, 100) == q['episode_key'] for a in range(4, 172)):
        return all_routes, nread
    chip = {pixel(a, b) for a in range(x, x+w) for b in range(y, y+h)}
    border = {pixel(a, b) for a in range(x-1, x+w+1) for b in range(y-1, y+h+1)
              if a in (x-1, x+w) or b in (y-1, y+h)}
    if len(chip) == 1 and chip <= set(keys) and border == {'#414d63'}:
        return [all_routes[keys.index(next(iter(chip)))]], nread
    return all_routes, nread
