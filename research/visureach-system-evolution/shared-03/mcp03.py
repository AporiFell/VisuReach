"""Host-selected execution profile for the existing 0.6 research stdio tools."""
from argparse import ArgumentParser
import json
from pathlib import Path
import secrets
import sys

from adaptive import seal
from closure import Grant, wire
from joint03 import joint
import mcp02
from planner import require
from sources03 import MEDIA, PINS

CATALOG = dict(mcp02.T, frame_addresses=(
    'Return exact authorized integer PTS for the current ordered list of source ordinals. No observation.',
    {'ordinals': {'type': 'array', 'items': {'type': 'integer', 'minimum': 0},
                  'minItems': 1, 'maxItems': 96}}, ['ordinals']))


class Tools(mcp02.Tools):
    reference_dir = None

    def start(self):
        require(self.authorize(self.grant) is True, 'withdrawn source')
        if self.task is None:
            self.task, self.media = self.stack.enter_context(
                joint(self.path, self.grant, self.authorize, self.policy, reference_dir=self.reference_dir))
        self.task.guard()
        self.media.guard()

    def call(self, name, args):
        if name != 'frame_addresses':
            return super().call(name, args)
        require(type(args) is dict and set(args) == {'ordinals'}, 'wrong address input')
        self.start()
        ids = args['ordinals']
        require(type(ids) is list and 0 < len(ids) <= 96 and
                all(type(i) is int and 0 <= i < len(self.task.pts) for i in ids), 'bad address')
        result = mcp02.text(dict(pts=[self.task.pts[i] for i in ids], evidence='NOT_OBSERVED',
                                 stream=0, time_base=self.task.meta['time_base']))
        self.task.guard()
        return result


def serve(path, grant, authorize, profile='B', *, batch=False, pl=None, scorer_for=None, audit=False,
          reference_dir=None):
    """One task per process, no paths or preparation policy accepted over RPC."""
    with Tools(path, grant, authorize, profile, pl=pl, scorer_for=scorer_for, batch=batch) as tools:
        tools.reference_dir = reference_dir
        ready = False
        while line := sys.stdin.buffer.readline((1 << 20) + 1):
            request_id = None
            try:
                require(len(line) <= 1 << 20 and line.endswith(b'\n'), 'invalid request extent')
                r = json.loads(line, object_pairs_hook=mcp02.unique)
                require(type(r) is dict and r['jsonrpc'] == '2.0', 'invalid envelope')
                method = r['method']
                if ready and method == 'notifications/initialized' and 'id' not in r:
                    continue
                require(type(r['id']) in (str, int), 'invalid id')
                request_id = r['id']
                if method == 'initialize' and not ready:
                    ready = True
                    result = dict(protocolVersion='2025-11-25', capabilities={'tools': {}},
                                  serverInfo=dict(name='visureach-shared-03-research', version='0.1'))
                elif ready and method == 'tools/list':
                    result = dict(tools=[dict(name=k, description=d, inputSchema={
                        'type': 'object', 'properties': p, 'required': req,
                        'additionalProperties': False}) for k, (d, p, req) in CATALOG.items()])
                elif ready and method == 'tools/call':
                    p = r['params']
                    require(type(p) is dict and set(p) <= {'name', 'arguments'}, 'wrong params')
                    result = dict(content=tools.call(p['name'], p.get('arguments', {})))
                else:
                    raise ValueError('unsupported method')
                response = wire(dict(jsonrpc='2.0', id=request_id, result=result))
            except Exception:
                tools.close()
                print(wire(dict(jsonrpc='2.0', id=request_id, error=dict(
                    code=-32000, message='Request rejected and task closed.'))).decode(), flush=True)
                return
            print(response.decode(), flush=True)
        if audit and tools.task is not None:
            tools.task.guard()
            live = tools.cp.live if tools.cp else None
            detail = dict(media=tools.media.events, counters=tools.task.shared.snapshot())
            tools.close()  # The pinned plugin collects actual decoder counts at shutdown.
            detail['native'] = live.stats()['decoded'] if live else []
            print(wire(detail).decode(), file=sys.stderr, flush=True)


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('media', type=Path)
    parser.add_argument('case', choices=MEDIA)
    parser.add_argument('--profile', choices=list('BDEFG'), default='B')
    parser.add_argument('--prediloom', type=Path)
    parser.add_argument('--reference-dir', type=Path, help='host-only certified hash directory')
    parser.add_argument('--batch', action='store_true')
    parser.add_argument('--audit', action='store_true')
    args = parser.parse_args()
    name = MEDIA[args.case]
    root = args.media.resolve(strict=True)
    src = (root / (name + '.mp4')).resolve(strict=True)
    require(src.is_relative_to(root) and seal(src) == PINS[name], 'unbound media')
    g = Grant('s03-' + secrets.token_hex(12), PINS[name], 1)
    serve(src, g, lambda other: other == g, args.profile, batch=args.batch,
          pl=args.prediloom, audit=args.audit, reference_dir=args.reference_dir)
