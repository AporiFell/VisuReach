"""Mechanical presentation of the verified per-round results."""
import json
from readout01 import HERE, COUNTS, lines, rounds, main

OUT = HERE/"results"


def render(data):
    doc=[]
    add=doc.append
    add("# 逐轮联合测量\n")
    add("表中时间单位为秒，内存与临盘单位为 MiB。每配置一次独立任务。同源、同序、同一轮输入，执行器看不到未来。#298 比到第 12 轮，其余比较共同的前 10 轮。A 另含原始 U6-A 合同，不能把和局部臂的差额归功于单项优化。\n")
    add("![十轮累计及短片追加轮](cumulative.svg)\n")
    add("首答含准备和第一份完整查询投影，空发现仍是一份有效范围结果。第一轮累计还计入固定的两张原图核验。该时点只足以判断两个像素谓词。未测语义充分性。第 2–10 轮中位数按单轮响应计算。\n")
    add("|样本|策略|准备|首答|第 1 轮含核验|第 2 轮|第 3 轮|第 5 轮|第 10 轮|第 2–10 轮中位|")
    add("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for case in COUNTS:
        for lane,x in data[case]["lanes"].items():
            seq=[x["prepare"],x["first_result"]]+[x["cumulative"][i-1] for i in (1,2,3,5,10)]+[x["median_2_10"]]
            add(f"|{case}|{lane}|"+'|'.join(f"{v:.3f}" for v in seq)+"|")
    add("\n## 成本、解码与 Pareto 前沿\n")
    add("CPU 包含已回收子进程。分析解码量来自 FFmpeg 实际计数，不含时钟探测及证明。核验列为固定两图的交付和独立回读总帧次。缺失项以 — 表示，只计得 4 个解码进程。A 的另一次单图核验见独立记录。A 临盘取内部全量阶段按 inode 去重的采样峰，外层目录统计含同一文件的多个硬链接。根复用表示直接复用已测量的同通道根次数，不含轨迹、特征、Gray 或 A 的文件投影。\n")
    add("|样本|策略|截至轮|累计墙钟|CPU|RSS|PSS|临盘|分析解码|核验解码|根复用|")
    add("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for case in COUNTS:
        for lane,x in data[case]["lanes"].items():
            add(f'|{case}|{lane}|{x["through"]}|{x["wall"]:.3f}|{x["cpu"]:.3f}|'+
                ''.join(f'{x[k]/2**20:.1f}|' for k in ("rss","pss","disk"))+
                f'{x["decoded"]:,}|{x["proof_decoded"] or "—"}|{x["roots_reused"]}|')
    add("\n四臂比较只包含 B–E。逐项越低越好，至少一项严格更优且其他不差才算支配。六项指标包括墙钟、CPU、RSS、PSS、临盘与分析解码量。峰值采样及小差额会影响集合。\n")
    add("|样本|墙钟与 PSS 前沿|六项前沿|")
    add("|---|---|---|")
    for case in COUNTS:
        x=data[case]
        add(f'|{case}|{", ".join(x["wall_pss"])}|{", ".join(x["all_resources"])}|')
    add("\n## 成本回收\n")
    add("左侧策略对右侧策略，正净节省表示左侧更快。持续领先轮次指从该轮开始到共同终点都领先。若准备已更便宜，这仅表示首次领先。— 表示到终点仍无此观测。\n")
    add("|样本|比较|准备多付 s|首次领先|持续领先|终点净节省 s|")
    add("|---|---|---:|---:|---:|---:|")
    for case in COUNTS:
        for key,x in data[case]["savings"].items():
            add(f'|{case}|{key}|{x["preparation_premium"]:+.3f}|{x["first_ahead"] or "—"}|'+
                f'{x["sustained_through_end"] or "—"}|{x["net_s"][-1]:+.3f}|')
    add("\n## 单轮响应与完整支持\n")
    add("首轮只列请求本身，准备和证明单列在前表。#298 第 11 轮覆盖整源 R0，第 12 轮查询 E，原生 B 走完整必要窗口。另两个源第 11、12 轮为追加试验，D 和 E 从第 7 轮实际 DACF 行选出同一变化区间。独立 B 复核只用于校验，不并入原十轮计时。\n")
    for case in COUNTS:
        lanes=data[case]["lanes"]
        records={r["lane"]:rounds(r) for r in lines(OUT/(case+".jsonl"))}
        add("### Video-MME #"+case+"\n")
        add("|轮|请求|闭区间 PTS|返回数|"+"|".join(lanes)+"|")
        add("|---:|---|---|---:|"+"---:|"*len(lanes))
        for i,row in enumerate(records["D"]):
            op,a,b=row["query"]
            values=[f'{x["latency"][i]:.3f}' if i<len(x["latency"]) else "—" for x in lanes.values()]
            add(f'|{i+1}|{op}|{a}–{b}|{row["findings"]}|'+'|'.join(values)+'|')
        add("")
    add("关系返回数按测量记录计，E 按演化行计，AMR 按候选地址计，DACF 按相邻边计。零值只适用于当前范围和维度。")
    return "\n".join(doc)+"\n"


if __name__=="__main__":
    main(OUT,False)
    (OUT/"TABLES.md").write_text(render(json.loads((OUT/"summary.json").read_text())))
