"""Replay checks, receipt reconciliation, stage curves and Pareto sets, no media required."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'shared-02'))
from summarize02 import native, parity, record, req

HERE = Path(__file__).resolve().parent
RESULTS = HERE / 'results'
CASES = ('644', '381', '298', 'H02', 'H03')
MODES = 'ABCDEFG'
DIMS = ('wall', 'cpu', 'rss', 'pss', 'disk', 'decoded')
MIB = 1 << 20


def read(path):
    # A truncated final row must never silently shorten a replay.
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            yield json.loads(line)


def parse(row, ref):
    mode = row['lane']
    req(row['status'] == 'complete' and row['screen'], 'unfinished arm')
    p, proof, rounds = native(row)
    req([e['kind'] for e in row['events']] ==
        ['prepare', 'round', 'proof'] + ['round']*11 + ['done']
        and [r['k'] for r in rounds] == list(range(1, 13)), 'event sequence')
    end = row['events'][-1]
    # Reuse 02's actual native imported-clock, re-decode and receipt checks.
    record(dict(row, lane='D1'))
    req(len(rounds) == 12 and p['profile'] == mode and p['source'] == ref['source']
        and p['binding'] == ref['binding'] and p['frames'] == ref['frames'], 'wrong task')
    req([r['query'][0] for r in rounds] ==
        ['R0','R0','R0','R3','R4','amr','dacf','R0','R0','R0','R0','R0'], 'trajectory')
    req(all(len(r['query']) == 3 and all(type(v) is int for v in r['query'][1:])
            and r['query'][1] < r['query'][2] for r in rounds), 'invalid PTS')
    for a, b in [(0, 1), (8, 9)]:
        req(rounds[a]['query'] == rounds[b]['query'] and
            rounds[a]['result'] == rounds[b]['result'] and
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
    req(all(x['reject'] is None and 0 < x['requested'] <= 96 and
            0 < x['windows'] <= 8 and x['requested'] <= x['decoded'] <= x['cap']['frames']
            <= min(1536, 384*x['windows']) and 0 < x['packets'] <= x['cap']['packets']
            == x['cap']['frames'] + 24*x['windows'] for x in legs), 'unexpected fallback')
    req(end['analysis']['decoder_log_missing'] == 0, 'missing ffmpeg logs')
    req((p if mode in 'EFG' else rounds[6])['decode']['decoded_confirmed'] == p['frames'],
        'expected exactly one whole analysis pass')
    req(all(step['retention'].get('scan_frames', 0) ==
            (p['frames'] if mode in 'EFG' or i >= 7 else 0)
            for i, step in enumerate((p, *rounds))), 'wrong DACF scan stage or count')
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
            event = next(seek, None)
            req(event is not None and event['requested'] == num-emitted, 'unassigned seek')
            actual = event['decoded']
        emitted = num
        work.append(actual)
    req(next(seek, None) is None and ff == end['analysis']['decoded_confirmed'], 'counter mismatch')
    d = end['cost']
    billed = proof[0]['proof']['decoded_total']
    trace, = (x for x in end['operations'] if x['kind'] == 'node_delivery_trace')
    req(billed == sum(x['decoded'] for x in trace['decoded']), 'original decoder accounting')
    sampled = row['sampled']
    req(all(sampled[k] > 0 for k in ('rss','pss','samples')), 'missing peak samples')
    cum = [p['cost']['wall'], proof[0]['cumulative']['wall']] + [
           r['cumulative']['wall'] for r in rounds[1:]]
    times = [p['cost']['wall']] + [r['cost']['wall'] for r in rounds]
    analysis = ff + sum(x['decoded'] for x in legs)
    req(cum == sorted(cum) and all(t > 0 for t in times) and d['wall'] >= cum[-1]
        and analysis == sum(work)+p['decode']['decoded_confirmed'], 'invalid cost')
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


def frontier(profiles, dims=DIMS):
    def dominated(a, b):
        return all(a[k] >= b[k] for k in dims) and any(a[k] > b[k] for k in dims)
    return [k for k in MODES if not any(dominated(profiles[k], x) for x in profiles.values())]


def load(folder=RESULTS, *, include_reverse=True):
    certificates = list(read(folder/'certify.jsonl'))
    refs = {r['case']: r for r in certificates}
    req(len(certificates) == len(refs) == len(CASES) and set(refs) == set(CASES),
        'missing or duplicate certificate')
    data = {}
    for case in CASES:
        files = [case+'.jsonl']
        rows = list(read(folder / files[0]))
        req(sorted(r['lane'] for r in rows) == list(MODES), 'missing or duplicate primary arm')
        if case == '644' and include_reverse:
            for order in ('BA', 'DC', 'GFE'):
                f = folder / ('644-'+order.lower()+'.jsonl')
                if f.exists():
                    extra = list(read(f))
                    req(''.join(r['lane'] for r in extra) == order, 'incomplete reverse control')
                    rows.extend(extra)
                    files.append(f.name)
        seals = [parity(r) for r in rows]
        req(all(r['case'] == case for r in rows) and all(s == seals[0] for s in seals),
            'ordered outputs or proof changed')
        receipts = [[v['receipt'] for v in native(r)[2]] for r in rows]
        req(all(v == receipts[0] for v in receipts), 'changed support accounting')
        lanes = defaultdict(list)
        for r in rows:
            x = parse(r, refs[case])
            lanes[x['mode']].append(x)
        profiles = {mode: med(arms) for mode, arms in lanes.items()}
        front = frontier(profiles)
        data[case] = dict(files=files, sequence=''.join(r['lane'] for r in rows), lanes=dict(lanes),
                          summary=profiles, front=front, parity=seals[0],
                          time_pss=frontier(profiles, ('wall','pss')))
    return data


def table(data):
    lines = ['# 逐轮墙钟、解码与资源', '',
        '单位为秒和 MiB。每个样本独立比较。多次运行取各列中位数，帧次中位数允许出现半帧。原始运行保留在各组 JSONL。'
        '准备、首查询返回、首轮原图核验结束均从任务开始计时。总耗时另含清理。', '',
        '前沿同时最小化墙钟、CPU、进程树采样峰 RSS 与 PSS、临盘峰值及分析加原图解码帧次。'
        'FFprobe 的完整帧记录数单列。读写是 Linux 块设备记账，分析解码合并 FFmpeg 和有界读取器。', '']
    for case, group in data.items():
        profiles = group['summary']
        seq = ' / '.join([group['sequence'][:7]] + [f[4:-6].upper() for f in group['files'][1:]])
        links = ' · '.join(f'[{name}]({name})' for name in group['files'])
        lines += [f'## {case}', '', f'[逐轮曲线]({case}.svg) · {links}', '',
                  f'各文件内顺序 {seq} · '
                  f'六维 Pareto 前沿 **{" / ".join(group["front"])}** · '
                  f'墙钟与 PSS 前沿 **{" / ".join(group["time_pss"])}**', '',
                  '|路径|准备|首查询|首轮核验|总墙钟|CPU|RSS|PSS|临盘|块读|块写|时钟帧记录¹|分析解码|原图解码|',
                  '|---|'+'---:|'*13]
        for k in sorted(profiles):
            r = profiles[k]
            vals = [r['times'][0]] + [r[a] for a in
                ('q1','proof','wall','cpu','rss','pss','disk','read_mib','write_mib')]
            lines.append('|'+k+'|'+'|'.join(f'{a:.2f}' for a in vals)+'|'+
                         '|'.join(f'{r[a]:.10g}' for a in ('ffprobe','analysis','native'))+'|')
        lines += ['', '¹ 仅指独立全帧 FFprobe。融合路径在分析解码时生成完整时钟。']
        for field, title in [('times','各轮耗时，R1 单列查询本身'),
                             ('cum','累计耗时，R1 起含独立核验'),
                             ('work','各轮分析解码帧次，含预读，不含独立核验')]:
            lines += ['', '### '+title, '', '|路径|准备|'+'|'.join(f'R{i}' for i in range(1,13))+'|',
                      '|---|'+'---:|'*13]
            for k in sorted(profiles):
                fmt = '.10g' if field == 'work' else '.3f'
                lines.append('|'+k+'|'+'|'.join(format(v,fmt) for v in profiles[k][field])+'|')
        if len(group['files']) > 1:
            lines += ['', '### 主实验与反序复测', '',
                      '每项按主实验 / 复测列示，CPU 绑定见原始记录。', '',
                      '|路径|准备|首轮核验|总墙钟|CPU|PSS|分析解码|原图解码|',
                      '|---|'+'---:|'*7]
            for k, lane in sorted(group['lanes'].items()):
                if len(lane) < 2:
                    continue
                vals = [[r['times'][0]] + [r[i] for i in
                         ('proof','wall','cpu','pss','analysis','native')] for r in lane]
                lines.append('|'+k+'|'+'|'.join(' / '.join(format(v, '.2f' if i<5 else '.10g')
                             for v in pair) for i, pair in enumerate(zip(*vals)))+'|')
        lines.append('')
    return '\n'.join(lines)


def ablation(folder, case):
    data = []
    for item in read(folder / ('cache'+case+'.jsonl')):
        c = item['counters']
        data.append(['none' if item['drop'] == 'all' else item['drop'],
                     round(item['cost']['wall'], 3), round(item['cost']['cpu'], 3),
                     item['seek_count'], item['decoded'], c['sift_builds'], c['lk_calls'],
                     c['track_builds'], sum(q['roots']['new'] for q in item['steps'])])
    return data


def observed(folder, data):
    primary = load(folder, include_reverse=False)
    columns = ('q1','proof','wall','cpu','rss','pss','disk','analysis','native','seek')
    fields = ['first_query_s','first_verified_s','wall_s','cpu_s','rss_MiB','pss_MiB',
              'temp_peak_MiB','analysis_frames','native_proof_frames','bounded_batches']

    def metrics(groups):
        return {case: {k: [round(v[x], 2) for x in columns] for k, v in g['summary'].items()}
                for case, g in groups.items()}

    return dict(provenance='Derived from the complete worker JSONL. Primary excludes reverse '
                'controls. Medians and fronts use unrounded inputs. Cache times exclude setup.',
                fields=fields, order={k:g['sequence'] for k, g in primary.items()},
                primary=metrics(primary),
                pareto_before_rounding={k:''.join(g['front']) for k, g in primary.items()},
                cumulative644_s={k:[round(t, 2) for t in r['cum']]
                                 for k, r in primary['644']['summary'].items()},
                analysis644_frames={k:r['work'] for k, r in primary['644']['summary'].items()},
                files={k:g['files'] for k, g in data.items()}, median=metrics(data),
                median_pareto={k:''.join(g['front']) for k, g in data.items()},
                time_pss_pareto={k:''.join(g['time_pss']) for k, g in data.items()},
                cache298_fields=['store_removed','wall_s','cpu_s','seeks','decoded',
                                 'sift_builds','lk_calls','track_builds','new_roots'],
                **{'cache'+case:ablation(folder, case) for case in ('298','381')
                   if (folder/('cache'+case+'.jsonl')).exists()})


def cache_table(folder):
    lines = []
    for case in ('298','381'):
        name = 'cache'+case+'.jsonl'
        if not (folder/name).exists():
            continue
        rows = ablation(folder, case)
        req(len(rows) == 12, 'incomplete cache ablation')
        lines += [f'## {case} 单项缓存消融', '', f'[{name}]({name}) · 七轮局部查询，'
                  '不含准备。时间按正序 / 反序列示，两次工作量分别核对。none 为全部保留。', '',
                  '|移除项|墙钟 s|CPU s|Seek 批次|解码|SIFT|LK|轨迹构建|新根|',
                  '|---|'+'---:|'*8]
        for a, b in zip(rows[:6], reversed(rows[6:]), strict=True):
            req(a[0] == b[0] and a[3:] == b[3:], 'nonrepeatable cache work')
            lines.append(f'|{a[0]}|{a[1]:.3f} / {b[1]:.3f}|{a[2]:.3f} / {b[2]:.3f}|'+
                         '|'.join(map(str, a[3:]))+'|')
        lines.append('')
    return '\n'.join(lines)


def tables(folder, data):
    return (table(data)+'\n'+cache_table(folder)).rstrip()+'\n'


if __name__ == '__main__':
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else RESULTS
    print(tables(folder, load(folder)), end='')
