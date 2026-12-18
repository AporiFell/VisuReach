"""Exercise stdout AND actual independent Node decodes, including a foreign receipt."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from closure import wire


def run(media, case, mode, old_id=None):
    cmd = [sys.executable, '-B', str(Path(__file__).with_name('mcp03.py')),
           media, case, '--profile', mode, '--audit']
    if mode == 'G':
        cmd.append('--batch')
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as p:
        seq = 0

        def call(method, **params):
            nonlocal seq
            seq += 1
            p.stdin.write(json.dumps(dict(jsonrpc='2.0', id=seq, method=method, params=params)) + '\n')
            p.stdin.flush()
            doc = json.loads(p.stdout.readline())
            assert doc['id'] == seq
            return doc

        def tool(name, **args):
            return call('tools/call', name=name, arguments=args)['result']['content']

        def text(name, **args):
            return json.loads(tool(name, **args)[0]['text'])

        try:
            call('initialize')
            names = sorted(x['name'] for x in call('tools/list')['result']['tools'])
            assert text('locate')['status'] == text('retrieve')['status'] == 'DISABLED'
            src = text('source_info')
            assert src['checkpoint'] == 'PARTIAL'
            if old_id:
                bad = call('tools/call', name='claim_verify', arguments=dict(evidence_ids=[old_id]))
                assert 'error' in bad and p.wait(timeout=15) == 0
                return
            mid = src['frames']//2
            order = [mid+13, mid, mid, 60, 72]
            clock = text('frame_addresses', ordinals=order)
            hi, lo, same, a, b = clock['pts']
            assert hi > lo == same > b > a and clock['evidence'] == 'NOT_OBSERVED'
            results = []
            for op, low, high in [('dacf', src['first'], src['last']), ('R0', lo, hi),
                                  ('R0', lo, hi), ('R3', a, b), ('R4', a, b)]:
                v = text('observe', operation=op, lo=low, hi=high, limit=1)
                assert v['status'] == 'COMPUTED' and v['evidence'] == 'NOT_OBSERVED'
                if op == 'dacf':
                    assert v['total'] == src['frames']-1
                if len(results) == 2:
                    assert v['accounting']['new'] == 0 and v['accounting']['reused'] > 0
                results.append(v['whole_result_sha256'])
            assert results[1] == results[2]
            lead, *pictures = tool('delivery_request', pts=[a, b])
            ids = re.findall(r'evidence_id=(\S+)', lead['text'])
            assert len(ids) == len(pictures) == 2
            attachments = [sha256(base64.b64decode(x['data'], validate=True)).hexdigest() for x in pictures]
            v = text('claim_verify', evidence_ids=ids)
            assert v['source_integrity'] == 'verified'
            originals = [x['redecoded_sha256'] for x in v['items']]
            assert len(originals) == 2
            p.stdin.close()
            line = p.stderr.read()
            assert line.startswith("{"), line[-600:]
            audit = json.loads(line)
            assert p.wait(timeout=15) == 0
            dec = audit['native']
            assert len(dec) >= 3 and sum(x['encoded'] for x in dec) >= 4 and all(
                x['errors'] == 0 for x in dec)
            assert any(e['kind'] == 'bounded' and not e['reject'] for e in audit['media'])
            return dict(case=case, profile=mode, tools=names, outputs=results,
                        originals=originals, attachments=attachments, verified=2, audit=audit), ids[0]
        finally:
            if p.poll() is None:
                p.terminate()


if __name__ == '__main__':
    media, case = sys.argv[1:]
    x, receipt = run(media, case, 'B')
    y, _ = run(media, case, 'G')
    assert all(x[k] == y[k] for k in ('outputs', 'originals', 'attachments'))
    run(media, case, 'B', receipt)
    print(wire(dict(arms=[x, y], rejected_previous_task=True)).decode())
