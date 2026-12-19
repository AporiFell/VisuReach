"""Deterministic plain SVG plots of the sealed replay data."""
from math import ceil, log10
from pathlib import Path
import sys

from summarize03 import load, RESULTS

COLORS = dict(A='#475569', B='#1d4ed8', C='#b45309', D='#c02666',
              E='#7e57c2', F='#007665', G='#0084a8')
LABELS = ['D1 顺序', '精确 Seek', 'D3 顺序', 'D3 Seek', '独立预扫', '融合', '融合驻留']


def figure(case, group):
    rows = group['summary']
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="828" viewBox="0 0 1160 828">',
           '<rect width="1160" height="828" fill="#fcfdff"/>',
           '<g font-family="Noto Sans CJK SC,Microsoft YaHei,sans-serif" fill="#142538">']

    def text(x, y, value, size=15, color='#44586c', bold=False, anchor='start'):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                   f'fill="{color}" font-weight="{700 if bold else 400}">{value}</text>')

    def xcoord(i):
        return 86 + 84*i

    text(42, 47, f'{case}   /   首轮准备与 12 轮观察', 27, '#142538', True)
    count = sorted(set(map(len, group['lanes'].values())))
    note = '各路径单次' if count == [1] else '各路径两次中位数' if count == [2] else '各路径 1–2 次'
    text(1110, 44, 'SHARED 03     •     D1     /     ' + note, 14, '#4b6479', True, 'end')
    for i, (mode, color) in enumerate(COLORS.items()):
        x = 42 + i*154
        svg.append(f'<rect x="{x}" y="76" width="10" height="10" fill="{color}"/>')
        text(x+16, 88, mode+'  '+LABELS[i], 15, color, True)
    for field, top, title in [('cum', 154, '累计时间（秒）'), ('times', 508, '各轮耗时（秒，对数刻度）')]:
        text(42, top-23, title, 18, '#142538', True)
        top_label = 'R1 包含两张原图的交付与独立核验' if field == 'cum' else '准备与查询分开计时，R1 仅含测量'
        text(1110, top-23, top_label, 14, anchor='end')
        height = 236
        if field == 'cum':
            step = 50 if case == '644' else 5
            maximum = step*ceil(max(row[field][-1] for row in rows.values())/step)
            ticks = range(0, maximum+1, step)
            def ratio(value):
                return value/maximum
        else:
            ticks = [0.01, 0.1, 1, 10, 100] if case == '644' else [0.001, 0.01, 0.1, 1, 10]
            while max(max(z[field]) for z in rows.values()) > ticks[-1]*2:
                ticks.append(ticks[-1]*10)
            while min(min(z[field]) for z in rows.values()) < ticks[0]:
                ticks.insert(0, ticks[0]/10)
            def ratio(value):
                return (log10(value)-log10(ticks[0])) / (log10(ticks[-1]*2)-log10(ticks[0]))
        svg.append(f'<rect x="{xcoord(7)-23}" y="{top}" width="46" height="{height}" fill="#e5edf7"/>')
        for value in ticks:
            y = top+height*(1-ratio(value))
            svg.append(f'<path d="M86 {y:.2f}h1008" stroke="#d9e3ee" fill="none"/>')
            text(71, round(y+5), str(value), 13, anchor='end')
        for j in range(13):
            text(xcoord(j), top+height+25, '准备' if not j else 'R'+str(j), 14, bold=j==7, anchor='middle')
        for mode in 'ACDEGBF':
            color = COLORS[mode]
            points = []
            for i, value in enumerate(rows[mode][field]):
                r = ratio(value)
                assert 0 <= r <= 1
                points.append((xcoord(i), top+height*(1-r)))
            xy = ' '.join(f'{x},{y:.2f}' for x, y in points)
            dash = 'stroke-dasharray="7 5"' if mode in 'CDE' else ''
            svg.append(f'<polyline points="{xy}" stroke="{color}" stroke-width="2.4" {dash} fill="none"/>')
            for i, (x, y) in enumerate(points):
                v = rows[mode][field][i]
                svg.append(f'<circle cx="{x}" cy="{y:.2f}" r="3.6" fill="{color}" stroke="#fff" stroke-width=".8">'
                           f'<title>{mode} · R{i} · {v:.4f} s</title></circle>')
    text(42, 806, 'R7 全帧 DACF    /    R8 中段    /    R9、R11 随机跳转    /    R10 重复    /    R12 片尾', 14)
    text(1110, 806, '累计至 R12，清理另计', 14, anchor='end')
    return '\n'.join(svg + ['</g>', '</svg>', ''])


if __name__ == '__main__':
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else RESULTS
    for name, item in load(folder).items():
        (folder / (name+'.svg')).write_text(figure(name, item))
