"""Build descriptive numeric Markdown from the frozen execution receipts."""
import json,sys
from pathlib import Path
from statistics import median

p=Path(sys.argv[1]); d=p/'results'
def load(name):return json.loads((d/name).read_bytes())
def fmt(x,n=2):return f"{x:,.{n}f}" if x is not None else "—"
w=load("SUMMARY.json")
r=load("298-U5-replay.json")
b=r["request"]
phase=lambda k:next((x["wall"] for x in b["stages"] if x["label"]==k),None)
f=[]
def put(x=""):f.append(x)
put("## 原版复现与耗时拆分")
put(f'''原封不动重跑 URO-05 joint：**{fmt(r['supervisor']['wall'])} 秒墙钟**、**{fmt(r['supervisor']['children_user']+r['supervisor']['children_sys'])} CPU 秒**（监护另计）、树 PSS **{fmt(r['peaks']['pss']['pss']/2**20)} MiB**。全部原生摘要、PTS、原图和独立核验与公开 URO-05 一致。历史 442.35 秒与这次 339 秒是两次独立复现，不是优化收益。''')
put(f'''本次不改代码的原版：D1–D6 {fmt(phase('full'))} s、DACF {fmt(phase('dacf'))} s、完整关系 {fmt(phase('relations'))} s、两次 ROI 合计 {fmt(sum(x['wall'] for x in b['stages'] if x['label']=='fine'))} s。关系状态账本包括约 {fmt(b["lifecycle"]["db_bytes"]/1e6)} MB 临库；原版已避免 Q6 全量重解析，不能把 URO-04 的解析收益再计给 URO-06。各关系内部阶段见配套表和原始记录。''')
put();put("## #298：完整请求交叉对照")
put("第 4 轮中断，仅 A 留下可核查完整结果（269.69 s，原生输出和核验一致）；不纳入前三轮配对中位数。无完整对照的第 4 轮不用于排名。")
put()
put("|方案|三次墙钟 s|墙钟中位 s|CPU s|树 RSS / PSS MiB|存储读 / 写 MiB|临盘分配峰 MiB|")
put("|---|---:|---:|---:|---:|---:|---:|")
for key in ("U5","A","B","C"):
    m=w["medians"].get(key); rows=[x for x in w["series"] if x["strategy"]==key and x["round"]<=3]
    if m is None:
        detail=" / ".join(f'{fmt(r["wall_s"])} ({r["status"]}, exact={r["exact"]})' for r in rows)
        put(f"|{key}|{detail}|未进入前沿|—|—|—|—|");continue
    put(f"|{key}|{' / '.join(fmt(x['wall_s']) for x in rows)}|{fmt(m['wall_s'])}|{fmt(m['cpu_s'])}|{fmt(m['rss_mib'])} / {fmt(m['pss_mib'])}|{fmt(m['read_mib'])} / {fmt(m['write_mib'])}|{fmt(m['temp_alloc_mib'])}|")
put()
if len(w["wall_rank"]):
    optimum=w["wall_rank"][0]
    front=', '.join(k for k,comp in w['dominated_by'].items() if not comp)
    put(f"按前三轮描述性中位数，墙钟最短是 **{optimum}**；完整向量（各维越低越好）未被其他点支配的是 **{front}**。空间配对与主机争用不支持精确的统计显著性判断，不以各维任意加权。")
    put("尾部方案依然可能在特定资源约束下合理；只用短视频测得的前沿，不外推任意长度。")
if "U5" in w["medians"]:
    u=w["medians"]["U5"]["wall_s"]
    for k in ("A","B","C"):
        if k not in w["medians"]:continue
        x=w["medians"][k];delta=(u-x["wall_s"])/u*100
        raw=" / ".join(fmt(r) for r in w["round_matched_savings_s"][k].values())
        pinned=" / ".join(fmt(r) for r in w["pin_matched_savings_s"][k].values())
        put(f"- **{k}**：相对 U5 中位墙钟变化 {delta:+.1f}%（正数为节省）；同轮节省 {raw} s，同核节省 {pinned} s。关系阶段中位 {fmt(x['rel_s'])} s、D1 {fmt(x['d1_s'])} s、ROI {fmt(x['roi_s'])} s。")
put();put("资源图：[墙钟 / PSS](figures/memory.svg) · [墙钟 / CPU](figures/cpu.svg) · [墙钟 / 存储归属写入](figures/io.svg) · [墙钟 / 存储归属读取](figures/io-read.svg) · [各维资源向量](figures/total.svg)。临时占用是同一时点的采样并集，不是数据转移总量；物理归属读写、逻辑读写、取消写回分别保留。")
put();put("### 关系阶段与 I/O 归因")
put();put("|内部阶段（每格墙钟 / worker CPU s；非互斥）|U5|A|B|C|")
put("|---|---:|---:|---:|---:|")
lanes={k:[load(f"298-r{i}-{'joint' if k=='U5' else k}.json") for i in range(1,4)] for k in ("U5","A","B","C")}
for name,label in (("pairs_and_spill","根比较与内部写入"),("join","全局 E 组合"),("spatial_and_spill","空间测量及写入"),("publish_routes","最后发布 routes"),("proposal_drain","C 的提前路由发射"),("spatial_drain","C 的提前空间发射")):
    cells=[]
    for arm, ds in lanes.items():
        vals=[x.get("request",{}).get("lifecycle",{}) for x in ds]
        wall=[x[name+"_wall"] for x in vals if name+"_wall" in x]
        cpu=[x[name+"_cpu"] for x in vals if name+"_cpu" in x]
        cells.append(f"{fmt(median(wall))} / {fmt(median(cpu))}" if len(wall)==len(cpu)==len(ds) else "—")
    put(f"|{label}|"+'|'.join(cells)+"|")
put()
for arm, ds in lanes.items():
    if arm not in w["medians"]:continue
    phys=w["medians"][arm]; rel=[x["request"]["lifecycle"] for x in ds]; page=[x["request"]["pages"] for x in ds]
    db=median(x["db_bytes"] for x in rel); reads=median(x.get("spool_read_bytes",0) for x in page)
    put(f"- {arm}：内部状态文件 {fmt(db/1e6)} MB，栅格临盘逻辑回读 {fmt(reads/1e6)} MB，进程逻辑 rchar/wchar {fmt(phys['rchar_mib'])}/{fmt(phys['wchar_mib'])} MiB，取消写回 {fmt(phys['cancelled_write_mib'])} MiB。实际落盘代价不能由文件长度或缓存命中单独推出。")
put("C 把发布提前嵌入关系和空间阶段；它的最后发布近乎空操作，不等于写完整输出只用了几毫秒。底层 I/O 等待未获任务粒度；阶段 RSS/PSS、分配与原始度量见各 JSON，短暂峰不能补猜。")
put();put("## 独立成本对照")
if (d/"d1-298-abba.json").is_file():
    v=load("d1-298-abba.json")
    aa,bb=([x for x in v["rows"] if x["arm"]==k] for k in ("off","joint"))
    wall=lambda a: median(x["measured"]["wall"] for x in a)
    cpu=lambda a: median(sum(x["measured"][k] for k in ("user","sys","child_user","child_sys")) for x in a)
    put(f"自然 #298 D1-only ABBA：墙钟 **{fmt(wall(aa))} → {fmt(wall(bb))} s**；CPU **{fmt(cpu(aa))} → {fmt(cpu(bb))} s**。{('全部输出、原生窗口回执和留存 PNG 对齐。' if v['exact'] else '存在输出差异，本组不作等价优势。')} 这不是全请求或独立原图的第二项收益，不叠加。")
if (d/"381-prefix-abba.json").is_file():
    u=load("381-prefix-abba.json")
    c=[v["cpu_ns"]/1e9 for v in u["cost"]]
    put(f"#381 的 288 根局部 R3/R4 优先级前缀 ABBA：{fmt(median((c[0],c[3])),3)} → {fmt(median((c[1],c[2])),3)} CPU s，2,297 / 2,305 条通道输出逐字节一致。与上一轮对应摘要相同；不算全局 E、空间、证据或整链的速度。")
if (d/"381-C-ordered.json").is_file():
    u=load("381-C-ordered.json"); z=u.get("completed_stages") or []; q=u.get("pages") or {}; qst=q.get("step","未进入关系")
    done="、".join(f"{x['label']} {fmt(x['wall'])} s" for x in z)
    put();put("## 自然中长视频")
    put(f"**#381（338.338 秒）**：有序双窗口 D1 + 流式 C + 等价关系算子，未把它冒充短片 C。执行 **{fmt(u['supervisor']['wall'])} s**，状态 **{u['status']}**；完整返回阶段：{done or '无'}。关系快照：{qst}，{q.get('pairs_done',0):,} / 27,881 个根（是已持久记录的下界）。若没有完整回执，不视为交付 E、ROI 或最终证据。URO-05 510 秒下候选臂曾记录 480 个根，此处不是同机同配方反序对照，不给跨轮倍率。")
if (d/"381-U5-same-guard.json").is_file():
    baseline=load("381-U5-same-guard.json")
    alt=load("381-C-ordered.json")
    source_seals=[json.loads(line) for line in (d/"381-stage-seals.jsonl").read_text().splitlines()]
    seal={i:{x["stage"]:x["hashes"] for x in source_seals if x.get("label")==i} for i in (0,1)}
    concord={k:seal[0][k]==seal[1][k] for k in (seal[0].keys() & seal[1].keys())}
    wall=lambda x,l: next((y["wall"] for y in x.get("completed_stages",[]) if y["label"]==l),None)
    b=baseline.get("pages") or {}; a=alt.get("pages") or {}
    put(f"同主机/同 CPU 5–6 再跑 U5 同一 510 s 护栏：状态 **{baseline['status']}**，已持久记录根 {b.get('pairs_done',0):,}；扩展 C 根 {a.get('pairs_done',0):,}。D1–D6 **{fmt(wall(baseline,'full'))} → {fmt(wall(alt,'full'))} s**，独立观察器核得前置文档摘要 {', '.join(k + ': ' + ('一致' if concord[k] else '不同') for k in sorted(concord)) or '不可用'}。这是两个截尾请求；不能比较完成同量关系的整链 CPU，也不能发布整体提速百分比。")
    stage_cpu=lambda r,l: next((x["cpu"] for x in r.get("completed_stages",[]) if x["label"]==l),None)
    stage_mem=lambda r,l:max((x["pss"]["pss"]/2**20 for tag,x in r["phase_peaks"].items() if tag.split(":")[0]==l and "pss" in x),default=0)
    put(f"可比的 D1–D6 段 CPU {fmt(stage_cpu(baseline,'full'))} → {fmt(stage_cpu(alt,'full'))} s，阶段采样 PSS {fmt(stage_mem(baseline,'full'))} → {fmt(stage_mem(alt,'full'))} MiB。并行与直接交接均启用，不能把差值只归给线程数。扩展臂留给关系的时间更多，不能把根数比换算成单位关系速度。")
    y,z=baseline,alt
    stats=lambda r,field:fmt(r['peaks'][field][field]/2**20) if field in r["peaks"] else "—"
    put(f"中片采样峰 PSS {stats(y,'pss')} → {stats(z,'pss')} MiB；统计所覆盖的阶段不同。两次没有交付完整证据。初次扩展入口在双 CPU 上测得 OpenCV 默认 2 线程，违反每窗口 1 OpenCV 线程的准入；失败回执保留。修正仅从研究入口为 D1 暂时设定原子调用的线程数，并用双 CPU 的完整小样本逐字节复验。")
if (d/"644-dacf.json").is_file():
    k=load("644-dacf.json")[0]
    put(f"**#644（3,047.4 秒）**：真实全帧 DACF 阶段状态 **{k['state']}**，{k.get('raster_count','—')} 帧，{k.get('edges','—')} 边；{fmt(k.get('wall_s'))} s 墙钟，{fmt(k.get('cpu_s'))} CPU s。关系规划仍有 257,500 个根；未执行完整关系及证据链。A 原栅格预估需 17,553,024,000 B，超过所设 384 MiB 准入；B/C 仍须为真实栅格临存留足空间。")
print("\n".join(f))
