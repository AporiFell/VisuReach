"""Replay checks, receipt reconciliation, stage curves and Pareto sets, no media required."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'shared-02'))
from summarize02 import native, parity, read, record, req

HERE = Path(__file__).resolve().parent
RESULTS = HERE / 'results'
CASES = ('644', '381', '298', 'H02', 'H03')
MODES = 'ABCDEFG'
DIMS = ('wall', 'cpu', 'rss', 'pss', 'disk', 'decoded')
MIB = 1 << 20


def parse(row, ref):
    mode = row['lane']
    req(row['status'] == 'complete' and row['screen'], 'unfinished arm')
    p, proof, rounds = native(row)
    end = row['events'][-1]
    # Reuse 02's actual native imported-clock, re-decode and receipt checks.
    record(dict(row, lane='D1'))
    req(len(rounds) == 12 and p['profile'] == mode and p['source'] == ref['source']
        and p['binding'] == ref['binding'] and p['frames'] == ref['frames'], 'wrong task')
    req([r['query'][0] for r in rounds] ==
        ['R0','R0','R0','R3','R4','amr','dacf','R0','R0','R0','R0','R0'], 'trajectory')
    for a, b in [(0, 1), (8, 9)]:
        req(rounds[a]['result'] == rounds[b]['result'] and
            rounds[b]['receipt']['accounting']['new'] == 0, 'replay')
    index = end['index']
    fused = mode in 'FG'
    counts = Counter(x['kind'] for x in index)
    req(counts['unified_ffprobe'] == int(not fused) and counts['fused'] == int(fused)
        and counts['clock_handoff'] == 1 and not counts['fusion_fallback']
        and not counts['reference'] and counts['seals'] == int(mode in 'BDE'), 'wrong access chain')
    for v in index:
        if v['kind'] in ('seals', 'fused'):
            req(v['bgr'] == ref['bgr'] and v['frames'] == p['frames'], 'pixel digest')
        if v['kind'] == 'fused':
            req(v['keys'] == ref['keys'] and
                (v['gray_bytes'] == 0 if mode == 'F' else 0 < v['gray_bytes'] <= 96*MIB),
                'fusion key or payload')
    req(not any(x['kind'] == 'node_ffprobe' for x in end['operations']), 'native reprobe')
    legs = [x for x in index if x['kind'] == 'bounded']
    req(all(x['reject'] is None and x['decoded'] <= x['cap']['frames'] and
            x['packets'] <= x['cap']['packets'] for x in legs), 'unexpected fallback')
    req(end['analysis']['decoder_log_missing'] == 0, 'missing ffmpeg logs')
    req((p if mode in 'EFG' else rounds[6])['decode']['decoded_confirmed'] == p['frames'],
        'expected exactly one whole analysis pass')
    # In the measured traces each nonempty request uses a single reader. Fallback
    # probes have their own negative suite and never enter this inference.
    seek = iter(legs)
    emitted = 0
    ff = p['decode']['decoded_confirmed']
    work = []
    for r in rounds:
        num = r['retention'].get('relation_emitted', 0)
        actual = r['decode']['decoded_confirmed']
        ff += actual
        if num > emitted and not actual:
            event = next(seek)
            req(event['requested'] == num-emitted, 'unassigned seek')
            actual = event['decoded']
        emitted = num
        work.append(actual)
    req(next(seek, None) is None and ff == end['analysis']['decoded_confirmed'], 'counter mismatch')
    d = end['cost']
    billed = proof[0]['proof']['decoded_total']
    sampled = row['sampled']
    cum = [p['cost']['wall'], proof[0]['cumulative']['wall']] + [
           r['cumulative']['wall'] for r in rounds[1:]]
    times = [p['cost']['wall']] + [r['cost']['wall'] for r in rounds]
    analysis = ff + sum(x['decoded'] for x in legs)
    return dict(mode=mode, wall=d['wall'], cpu=d['cpu'], rss=sampled['rss']/MIB,
                pss=sampled['pss']/MIB, disk=sampled['disk']/MIB, decoded=analysis+billed,
                analysis=analysis, native=billed, ffprobe=0 if fused else p['frames'],
                read_mib=d['read_bytes']/MIB, write_mib=d['write_bytes']/MIB,
                q1=rounds[0]['cumulative']['wall'], proof=proof[0]['cumulative']['wall'],
                times=times, cum=cum, work=[p['decode']['decoded_confirmed'], *work],
                seek=len(legs), cpus=p['affinity'])


def med(rows):
    return {k: [median(v) for v in zip(*(x[k] for x in rows), strict=True)]
            if k in ('times', 'cum', 'work') else median(x[k] for x in rows)
            for k in rows[0] if k not in ('mode', 'cpus')}


def dominated(a, b):
    return all(a[k] >= b[k] for k in DIMS) and any(a[k] > b[k] for k in DIMS)


def load(folder=RESULTS):
    refs = {r['case']: r for r in read(folder/'certify.jsonl')}
    data = {}
    for case in CASES:
        rows = list(read(folder / (case+'.jsonl')))
        seals = [parity(r) for r in rows]
        req(all(r['case'] == case for r in rows) and all(s == seals[0] for s in seals),
            'ordered outputs or proof changed')
        lanes = defaultdict(list)
        for r in rows:
            x = parse(r, refs[case])
            lanes[x['mode']].append(x)
        profiles = {mode: med(arms) for mode, arms in lanes.items()}
        front = [k for k in MODES if k in lanes and
                 not any(dominated(profiles[k], x) for x in profiles.values())]
        data[case] = dict(sequence=''.join(r['lane'] for r in rows), lanes=dict(lanes),
                          summary=profiles, front=front, parity=seals[0])
    return data


def table(data):
    lines = ['# 逐轮墙钟、解码与资源', '',
        '单位为秒和 MiB。每个样本独立比较。多次运行取各列中位数，原始运行保留在同名 JSONL。'
        '准备、首查询返回、首轮原图核验结束均从任务开始计时。总耗时另含清理。', '',
        '前沿同时最小化墙钟、CPU、进程树采样峰 RSS 与 PSS、临盘峰值及分析加原图解码帧次。'
        'FFprobe 的完整帧记录数单列。读写是 Linux 块设备记账，分析解码合并 FFmpeg 和有界读取器。', '']
    for case, group in data.items():
        profiles = group['summary']
        seq = group['sequence']
        lines += [f'## {case}', '', f'原始记录 [{case}.jsonl]({case}.jsonl) · 组内顺序 {seq} · '
                  f'Pareto 前沿 **{" / ".join(group["front"])}**', '',
                  '|路径|准备|首查询|首轮核验|总墙钟|CPU|RSS|PSS|临盘|块读|块写|时钟帧记录¹|分析解码|原图解码|',
                  '|---|'+'---:|'*13]
        for k in sorted(profiles):
            r = profiles[k]
            vals = [r['times'][0]] + [r[a] for a in
                ('q1','proof','wall','cpu','rss','pss','disk','read_mib','write_mib')]
            lines.append('|'+k+'|'+'|'.join(f'{a:.2f}' for a in vals)+'|'+
                         '|'.join(f'{r[a]:g}' for a in ('ffprobe','analysis','native'))+'|')
        lines += ['', '¹ 仅指独立全帧 FFprobe。融合路径在分析解码时生成完整时钟。']
        for field, title in [('times','各轮耗时，R1 单列查询本身'),
                             ('cum','累计耗时，R1 起含独立核验'),
                             ('work','各轮分析解码帧次，含预读，不含独立核验')]:
            lines += ['', '### '+title, '', '|路径|准备|'+'|'.join(f'R{i}' for i in range(1,13))+'|',
                      '|---|'+'---:|'*13]
            for k in sorted(profiles):
                fmt = 'g' if field == 'work' else '.3f'
                lines.append('|'+k+'|'+'|'.join(format(v,fmt) for v in profiles[k][field])+'|')
        lines.append('')
    return '\n'.join(lines)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit("Supply the fresh replay folder with certify.jsonl and the five per-case JSONL files. For published aggregates see results/TABLES.md.")
    print(table(load(Path(sys.argv[1]))))
