# URO-10 · Resource Scaling & Shared Visual Residency

独立研究分支，基线 URO-09 `444a32d3a2d63b6a0f7d49dba4722655ed535cbe`。祖先 URO-08 `20b36afb17f55b9e6302c75bbf8a16a44d3b2242`、URO-06 `59f975c95e2a599c48073014d188244888c01366`、URO-05 `a4d4bfddc06f9798f0d14cf4dec61692d7397ffb`。只改研究入口，不改运行产品、main、证据访问或 QCSF-6 PARTIAL。

## 恢复与校验

恢复的是 [lmms-eval/Video-MME 历史归档](https://huggingface.co/datasets/lmms-eval/Video-MME/tree/ead1408f75b618502df9a1d8e0950166bf0a2a0b) 的三个固定成员。由已允许的 Dot 云网络通过归档范围响应（206）逐个读取目标 ZIP 成员，核对成员名、归档大小、实际长度、CRC32、SHA-256。这次未遇到历史的 Codex Cloud 代理 403，不新增访问授权，不下载全量库，不上传原始媒体或证据。以下哈希同时由本研究的本地只读预检核对，[原始记录](results/availability.jsonl) 提供可复核状态：

|样本|历史长度 s|实际容量 B|SHA-256|
|--|--:|--:|--|
|298|38.533|10132661|`70eceac669f198c10a4b7da216ed2fdb58c0bfe5a39a2a7bd56207e91b5d3fc6`|
|381|338.338|15611676|`3babf618841cea0800bd4c6bf94d86ce455cc7e53cd351f64e0a80d6598f3895`|
|644|3047.4|98946723|`0d316d8cde6beeabb7a118036221f3a98855765a46e2660c1127218048c51073`|

## 原型和排除条件

|交接|决定|仍做的工作|
|--|--|--|
|DACF→关系 BGR24|同源修订、流、时钟、全部有序 (ordinal, PTS)、尺寸、色彩和 FFmpeg 配方校验后可借用不可变 BGR。|关系仍独立计算灰度、特征、几何、R0/R1/R3/R4、全局空间及 E；完成即释放 BGR 租约。|
|ROI一→ROI二|仅在已声明的固定轨迹预见下一次相同原始 RGB 支持时保留重叠的**完整原有窗口**；新模式单列。|每次各自 ROI、配准及排名依旧计算，不复用局部测量结果。|
|RGB↔BGR|已物化的 8 位 RGB/BGR 可精确交换通道；独立 FFmpeg 缩放方向、滤镜顺序和色彩转换不得仅凭尺寸宣布等价。|跨配方借用默认禁用。可用 untimed 字节控制审计。|
|Gray、GFTT、SIFT、LK|灰度转换仍遵各消费者原配方。GFTT R0 的上限是 240、source_tracks 是 300，不能把两者视为同一检测；SIFT 描述子保留原生命周期。LK 需**完全**相同有序点、参数、范围和方向，仅继承此前 U7 原理，不在 P0 累加。|不改变首次成功或候选顺序，不缓存未证明同身份的特征和比较，不替代原图核验。|
|D1、DACF、关系、ROI→原图核验|禁止，任何分析平面都不是原图、授权或独立证据。|原图交付后从源再次解码，独立检验 PTS、流、RGB 内容和原有回执。|

`profile(1/2/4)` 分别保留有明确消费者的数据上限，1 GiB 是各 ledger 上界之和；2 GiB 配置的状态、全局栅格、输入队列、结果队列、租约为 768/384/256/256/320 MiB，合计 1,984 MiB。4 GiB 配置只在同机安全时研究，本轮不填充更高预算。BGR 生产者若已持有精确覆盖的 bytes，直接借其不可变底层字节，而非为物化缓存再复制一次。关系 A 的无复制输入适配在所有新槽位共同开启，与旧 U6-A 的对比是联合差异。消费者仍可能持有 NumPy/OpenCV 私有工作区，不把有界像素 ledger 称为硬 RSS。临时文件、线程预取、串行提交、取消和释放仍受旧有监督。

|自然源|全帧数|BGR24（MiB）|关系全量 BGR+gray（GiB）|限制|
|--|--:|--:|--:|--|
|298|1,156|190.5|0.248|超过 URO-09 128 MiB 租约；320 MiB 租约可容纳。两个原有窗口是槽数上限，四槽不会产生第三个必要窗口。|
|381|8,112|1,336.8|1.741|320/640 MiB 租约不够；当前 URO-10 4 GiB 配置的 1,280 MiB 全局栅格上限也不接纳此源。应先测有界 510 秒及同量根对照，再考虑更高资源档位。|
|644|76,185|12,554.9|16.348|本机约 9.7 GiB 物理内存，单全 BGR 也不适合常驻。优先独立全帧阶段、兼容共享解码与有界分窗。不能因为更新缓存把 DACF 或比较计划算成完整请求。|

像素下界取 320×180、8 位通道，使用真实帧数计算，不含原图、时间轴、解码状态、特征、E、候选和 Python 开销，不是 RSS 预测。

## 复现

需要 URO-08 的冻结证据链、干净的 EvidenWeft 版本 `323df669bb806984e18c25b3a75756504d646491`、Linux 进程树和 FFmpeg。只用私有磁盘目录和已授权素材。先同一机确认空闲时段，禁止重量级并行研究，保持 monitor CPU 0、worker CPU 1,2,3,4 和数值依赖单线程。阶段限时针对整个任务；先严谨地区分 *超时/失败*、*完整但不匹配*、*完整且与冻结原生参考一致*。

```bash
export Q5_EW=/absolute/path/to/EvidenWeft
export P=/absolute/private/disk/directory
export MEDIA=/absolute/private/authorized/media
umask 077
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp"
pushd ../uro-08 >/dev/null; source env.sh; popd >/dev/null
python -B trials10.py "$MEDIA"
python -B trials10.py "$MEDIA" --case 298 --work "$P/whole" --out "$P/whole.jsonl" \
  --seconds 660 --arms joint U6-A A2 A2-hot A2-hot A2 U6-A joint
python -B frontier10.py "$P/whole.jsonl"
# Use an independently reserved diagnostic slot; not part of formal wall time:
taskset -c 1,2,3,4 python -B raster_audit.py "$MEDIA" 298
# Medium-only, fixed censoring guard; no inference from progress to end to end:
python -B trials10.py "$MEDIA" --case 381 --work "$P/medium" --out "$P/medium.jsonl" \
  --seconds 510 --arms joint 381-C 381-C joint
```

CPU 按一个逻辑核满载计算并与墙钟分列。RSS/PSS/USS 是进程树采样；阶段级 PSS 仅对采样覆盖的阶段有效，原图验证 Node 子进程的 CPU 待回收后进入总体计量，不能由 Python 阶段 CPU 推回。磁盘块归属、应用管道的逻辑读写和 retain/copy/hit 数分开记账。cgroup 配额和内存事件不存在于当前可见挂载时记为 null，不猜测没有限制。缺页、steal、压力量仅在平台提供时记录；整机指标无法单独归因给本任务。以下结果只发布汇总值和哈希，不发布像素、视频、原始核验记录或私有路径。

后续如需共用实验主机，`--hold /absolute/private/reservation.flag` 可阻止下一臂开始；删除协调旗标后继续。这个门不会暂停当前臂，等待独立记录，发生在本臂的 SHA 预热和计时以前。本轮已启动的整套自然矩阵未并发运行其他自然实验，也未中断在途臂。
