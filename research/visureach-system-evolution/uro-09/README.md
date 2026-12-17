# URO-09 · Resource–Latency Frontier

**PARTIAL，研究原型，不改生产默认。** 从 `research/visureach-uro-08@20b36afb17f55b9e6302c75bbf8a16a44d3b2242` 开始；祖先分别为 URO-05 `a4d4bfddc06f9798f0d14cf4dec61692d7397ffb`、URO-06 `59f975c95e2a599c48073014d188244888c01366`、URO-07 `53f754f691e735539892298868434145252441d1`。QCSF-6 保留 PARTIAL，不启动 BM02/BM03，不运行付费模型或发布产品。

## 问题与执行策略

本轮追求相同完整请求的墙钟缩短，不以占用最低为目标。独立消融两项：

1. **有序窗口并行。** 从 URO-06 A 的原生窗（30 秒）和 URO-08 compact 完成包出发，用一条原生连续 FFmpeg 解码流，最多 1、2 或 4 个工作槽。线程单独准备、计算和投影，主线程按原提交序消费；既不减少任何帧或原生窗口，也不更改首次成功、关系根、E 的原生遍历或输出。每个实验 arm 的总队列 RGB 与结果预算保持一致，槽数增加而非无界增加预取。过大包拒绝并回收进程和工作线程，不提交半成品。并行只针对 D1–D6 窗，未将关系根或 E 并行化。
2. **只有有消费者的数据才驻留。** Hot arm 在同一授权、同一视频和修订、单流、完全相同顺序时钟和 BGR 解码/色彩配方下，将 DACF 已读的全 BGR 输入向关系层借用；底层复用 URO-03 的身份、预算、TTL、撤销、生命周期检查。联结 URO-04 临时关系适配器时只令其 private global 的 probe/raster 回到当前受 URO-03 守卫的入口。原有关系输入序、Gray 转换、检测、几何、空间、演化、写出和验证均不省略。RGB 细化或源原图不共享该 BGR。复用计数是实际命中，完整上下文只披露通过新解码独立核验的一个原图。URO-05 的增量文件/分页与 A 的热状态照常工作。不会为“用满预算”保留无消费者数组。

URO-05、URO-06 A 未改动，作为冻结基线各运行两次。新 A-1/2/4 的统一布局兼容 U8 compact 并发；A-2/4+hot 相对各自 cold 才是热数据的独立消融。U5→U6-A 是整体架构对比，不将收益归因于单个内存参数。

## 逻辑准入不等于 RSS 或 PSS

|逻辑预算档|明确消费者与上限|本轮|
|---|---|---|
|1 GiB|A 的 256 MiB BGR+灰度、512 MiB 编码状态、128 MiB 原生窗待处理 RGB、128 MiB 已投影完成包。|1/2/4 槽均测试。共享的总包额度不随槽数倍增。|
|2 GiB|同上 + hot BGR 128 MiB，四项与额外有效载荷上限合计 1.125 GiB，不填满剩余。|2/4 槽各测试。|
|4 GiB|可由实现显式预留最高 384 MiB 完整 BGR 租约，超过容量须重算；U6 原状态与队列仍受限。|未验证性能；当前夹具的 BGR 包小于 128 MiB，无更大预算价值。|
|6/8/12 GiB|仅有自然重负载证据且有主机/cgroup 安全余量时再评估。|不跑，尤其 12 GiB 超过本机 RAM。|

以上分别为阵列像素及两种队列/状态载荷的逻辑准入，**没有约束** OpenCV 临时数组、Python 对象开销、进程启动、空间照片缓存、文件系统页缓存或所有媒体格式的实际峰值。PSS/RSS/USS 实测另列；RSS >3400 MiB 时窗口监控停止进程组是软守卫，不冒充 OS 硬限。cgroup v2 的配额/使用/事件若未映射，记录 null，不填“无限制”。可用内存至少 4 GiB，磁盘至少 4 GiB；本机实验 worker CPU 1–4，监测 CPU 0，OpenCV/BLAS 每工作线程单线程，实际线程峰包括 FFmpeg、Node等辅助线程。

## 真实媒体和退出规则

[素材准入检查](results/availability.jsonl) 保留 #298/#381/#644 的冻结 SHA。新执行环境没有可用的经授权原始成员，不能复用旧成绩作同机对照、替换近似版本、联网绕过限制或将合成片作为自然视频结论。历史 #381 URO-06 扩展阶段 D1–D6 的 424.09→243.01s / CPU 493.85→449.00s / PSS 812→1695 MiB 只作研究依据，不并入前沿。

自然顺序保留：严格验证 #298 位级输入、历史回执及完整请求之后才比较资源梯级；#381 在 **510 秒** 同守卫下单列全帧 D1–D6、等量原生根对照和完整链路，任何扩时仅是完整性探索，不合并；#644 只在安全资源下做完整栅格等阶段和容量实验，随后再看更多自然源。任何截尾只记录达到了什么阶段，不外推完成时墙钟。本轮自然实验均 **BLOCKED**。

## 复现

以固定基线检出本目录，使用锁定 [EvidenWeft](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) 和 URO-08 环境，不需模型权重。使用只对自己的磁盘目录；待所有其他研究矩阵停止再开跑，保持同样 CPU 亲和性。将 P 等值换成实际路径。记录预热、主机干扰及可观察配额。计时 C++/FFmpeg 内仍执行原生路径，没有替换输出或使用档案预测。

```bash
set -eu
umask 077
export P=/absolute/private/path
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp" Q5_EW=/path/to/pinned/EvidenWeft
pushd ../uro-08 >/dev/null
source env.sh
popd >/dev/null
export PYTHONPATH="$PWD:$PWD/../uro-08:$PYTHONPATH"
python -B workload.py "$P/frontier.mkv"
python -B matrix.py "$P/native" "$P/frontier.mkv" "$P/public-rows.jsonl"
taskset -c 1,2,3,4 python -B faults.py "$P/frontier.mkv" > "$P/faults.json"
python -B phases.py "$P/native" > "$P/phases.jsonl"
```

实测 Python 3.12、NumPy 2.3.5、OpenCV 5.1.0、SciPy 1.17.0、Pillow 13.0.0、psutil 7.2.2、FFmpeg 7.1.6 Debian，磁盘临时目录 overlayfs。公开 [原始逐次指标](results/frontier.jsonl) 和 [按阶段计量](results/phases.jsonl) 只保留合成控制的哈希和数值，不保留原视频、帧、临时路径和原证据。读取结果即可运行 `python -B readout.py --check` 重核三份原生输出、规范化回执、前沿和图。禁止将私有日志目录加入 Git。

## 指标解释

进程退出后计算完整墙钟和已回收子树 CPU，后者不含监视器 CPU（另列）。每一配置出现两次，七臂顺序及其反序，每个逻辑相邻对形成 ABBA 或 BAAB；这不提供一般统计置信。原生时钟、材料和工作脚本一致，每臂用读文件 SHA 预热，新 worker、新授权、新缓存，不清空系统缓存。Rchar/Wchar 包含授权读重验、管道及用户态缓冲；read_bytes/write_bytes 是内核存储归属字节、会受页缓存与回写时点影响。临时空间统计抽样已分配块，包括测试本身的短期审阅文件。记录 host steal 增量、CPU 亲和性、quota 可见性和临时存储种类。PSS/USS 两秒采样，可能遗漏短峰，RSS 约 120ms；绝不把 PSS 排序的偶然差值当作保留内存的物理因果量。

Pareto 不按任意权重加总，[summary](results/frontier-summary.json) 同时呈现双轴和全量资源向量的样本中位数前沿、实际重复的方向。记录边际 PSS 比率前要求两次 PSS 差都正向、时间变化方向一致、中位时差绝对值 ≥2% 且增加至少 8 MiB。即使满足也只是本夹具探索，不是内存单独贡献。吞吐量曲线是每个请求的描述性倒数，用相同任务换算，不是并行多用户吞吐。R0/GFTT/SIFT/光流融合、新的关系批处理、推理驻留没有测试，没有机制或性能背书。

[结果](RESULTS.md) · [资源曲线](frontier.svg) · [并行及边际收益](scaling.svg)

本轮还记录两次预算拒绝（[faults](results/faults.json)）。1 字节输入闸门在提交前拒绝；4×64 字节结果闸门在 4 个槽启动后拒绝并发取消请求，已运行的计算等待结束，不将其声称为即时中断。两种情况均无最终 manifest、无留存的工作线程或子进程。末个 U5 原始行因故障验证进程可能重叠而[隔离](results/quarantined.json)，仅作正确性证据，不入计时；按同一参数在空闲槽重跑一次。复现用从零开始的完整矩阵，无需人为制造重叠；`finish.py` 记录本次现场的替换和清洗方法。
