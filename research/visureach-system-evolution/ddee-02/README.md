# DDEE-02 · Adaptive Demand Execution & Scoped Acceleration

研究侧车，不改公开 main、原生算法、产品默认或独立核验；QCSF-6 仍为 PARTIAL。基准 [DDEE-01 • 7107afc](https://github.com/AporiFell/dsh-visureach/commit/7107afc3c75cdf2ec78d6ae13a5f70400cf0e5e1)，其祖先 [Demand Relationships • 3dd7216](https://github.com/AporiFell/dsh-visureach/commit/3dd721649b9e883903dcf31596f9c94f769aae11)、[URO-07 • 53f754f](https://github.com/AporiFell/dsh-visureach/commit/53f754f691e735539892298868434145252441d1)。URO-09 的 DACF→关系全量热 BGR 是独立实验，不能与此研究把速度相加。

[结果](RESULTS.md) · [状态及策略](adaptive.py) · [固定轨迹、原图证明、资源监控](experiment2.py) · [独立原生交接差分](check2.py)

## 五种执行策略

|名称|执行方式与边界|
|---|---|
| A | 原生完整分析一次，后续有序投影；不为预注册候选额外等待全量。|
| B | 原生 scoped 独立完成每次请求；阶段诊断使用同一冻结函数的插桩副本，但不捕获根、不装共享状态。|
| C | 用 DDEE-01 的精确 E 支持闭包只计算缺失根。C-raster 加有界 BGR/gray；C-features 再加同方向原生 GFTT/SIFT 单帧产物。|
| D | 第一轮走原生 scoped，初次回复前仅捕获私有的原生根和完成的栅格，不初始化增量任务。下一轮逐项重验后才接入已付状态。D-cold 对照仍重新探测整份时钟；D 使用同一受信原生探测签发的私有时钟。|
| E | D 的起点，加基于过去相同通道及同一原生窗内连续扩大历史的保守建议器；不读取实际未来问题。另有显式宿主批准的 `State.complete_remaining` 补全 API。|

- **保护语义：** 继承精确整数 PTS、原生比较窗口、DDEE-01 的 E 闭包、范围外全部必要见证及竞争第三段，保留原始顺序及首次成功。测量与证据完全分离。派生图项、候选、低分或未命中不得全局删除其他算法的候选。对象/ROI 未证明、规划器超出证明条件时保持未知或受信宿主回退。
- **交接不是导入投影。** 研究副本按固定代码 SHA 和精确源码锚点插桩，保留 native scoped 实际走过的有序根、所有成功/失败的 E 路径和空但已计算的根。交接绑定源、流、时基、完整时钟、Grant 代次、配方、请求和真实支持。检查 minimal closure ⊆ native completed，核对 E 路径地址及支持范围，将保留的兼容根重连并与原生当前投影逐字节相等后提交。原生输出没有的见证不从候选伪造；不匹配时清理状态，回到原增量路径并记录不可复用。单独 R4 与 E 下的 R4 见证不是同一公开测量。
- **允许合适容量，不积累任意结果。** 一任务一套 BGR/gray/特征 LRU 限有效载荷 64/24/24 MiB，值为只读数组；时钟 lease 只替代同一任务中本应重复的完整 FFprobe：签发前后核对文件身份，读取时核对同一文件、整源 SHA、任务及许可代次，仍运行原有流及旋转检查。没有新做 BGR → RGB 拷贝。灰度新增写入另记。缓存不共享到新 Grant，源读取前后仍核实 SHA。复用 GFTT 的固定 300/0.012/4 路径以及兼容单帧 SIFT，不复用整对匹配、方向相关 LK、历史见证或原图证明。独立核验始终走产品交付 + 自己重读两个环节。
- **保守的在线条件不是 80%。** E 只看已发生的两次同窗、同通道、根严格增长的查询，按末次新增根估算一次继续扩张，结合过去根阶段、跨度权重、剩余历史和已驻留栅格估算补窗。只有尾部在预测的下一次扩张内，且估计小于一次额外派发固定成本才补。信息不足则保留局部。用实际计时而非给根定统一秒数。仍未证明该代价模型、自然场景预测及采样误差可靠。未请求通道不预取；宿主显式 `complete_remaining(bounds, channels, max_new_roots=…)` 只补被许可范围/通道的缺根，不把别的通道状态冒作已经完成。没有把看全轨迹的最低成本当作在线策略表现。
- **Agent 接入。** 研究宿主可将 `State.evaluate` 和 `complete_remaining` 作为单任务测量能力，与 DDEE-01 的导航、DACF、AMR、独立证据接口分别注册。独立核验仍由同一已审计工具链执行。未组装或启动实时 Agent 服务，真实自主选择和答案时点 **BLOCKED**。现有 VisuReach、DACF、AMR、AKS-L、EvidenWeft、PrediLoom 不强制合流；没有接入生产调度。

## 复现

只在独立工作树运行。使用 [URO-07 依赖](../uro-07/README.md) 及同一实际 EW 源。准备专用私有临时目录，不提交视频、原图、精确坐标以外的见证生料、来源票据或临时日志。共享主机上串行运行并记录 CPU 亲和、RAM 和存储。以本目录作为工作目录：

```bash
umask 077
export Q5_EW=/absolute/clean/EvidenWeft
export TMPDIR=/absolute/private/scratch
mkdir -p "$TMPDIR"
source env.sh
test "$(git -C "$Q5_EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
git merge-base --is-ancestor 7107afc3c75cdf2ec78d6ae13a5f70400cf0e5e1 HEAD
python -B ../ddee-01/fixtures.py u4 "$TMPDIR/control.mkv"
python -B ../ddee-01/fixtures.py cfr "$TMPDIR/cfr.mkv"
python -B ../ddee-01/fixtures.py vfr "$TMPDIR/vfr.mkv"
taskset -c 1,2 python -B check2.py -v "$TMPDIR/control.mkv"
taskset -c 1,2 python -B experiment2.py matrix u4 "$TMPDIR/control.mkv" \
  --proof --repeat 2 --out "$TMPDIR/u4.jsonl"
taskset -c 1,2 python -B experiment2.py matrix u4 "$TMPDIR/control.mkv" \
  --proof --lanes A,B,C,D --queries 1 --repeat 2 --out "$TMPDIR/u4-one.jsonl"
for mode in cfr vfr; do
  taskset -c 1,2 python -B experiment2.py matrix "$mode" "$TMPDIR/$mode.mkv" \
    --lanes A,B,C,C-raster,C-features,D,E --out "$TMPDIR/$mode.jsonl"
done
```

自然媒体只读历史已授权且匹配完整 [冻结 SHA](../uro-03/academic/videomme_media_hashes.json) 的原件。不要改剪、重编码或只凭编号准入。允许 [冻结数据版本的官方分块](https://huggingface.co/datasets/lmms-eval/Video-MME/tree/ead1408f75b618502df9a1d8e0950166bf0a2a0b) 中按已知 ZIP 成员偏移读取；先验 CRC/长度及 SHA-256 后才进入私有临盘。本目录不会发布下载器、视频、汇编替代品或官方 QA 内容。自然比较里的本地 B 是**同一个原始源、同一个时钟、同一个原生 scoped 函数及固定测量投影**，关系 manifest 仅填源/时基/精确池约定，不假装产品目录或完整请求等价。

```bash
export NAT=/authorized/immutable/media
taskset -c 1,2 python -B experiment2.py matrix 298 "$NAT/4ZK-m01XSQ8.mp4" \
  --lanes B,C-raster,D,E --proof --out "$TMPDIR/298.jsonl"
taskset -c 1,2 python -B experiment2.py matrix 381 "$NAT/GWNzRtKzIRA.mp4" \
  --lanes B,D --out "$TMPDIR/381.jsonl"
taskset -c 1,2 python -B experiment2.py matrix 644 "$NAT/EVBCLAaflaw.mp4" \
  --lanes B --queries 1 --out "$TMPDIR/644.jsonl"
```

达到串行 worker 的墙钟或抽样树 RSS 上限即停止，留下已验证的独立比较，不把未做的臂当成功。候选只为固定验证预注册；测量为原生锁定输出；真实充分语义证据需经过独立判准、不能把图像交付时点冒作此指标。用户未请求官方问答、付费 API、BM02/BM03 或语言迁移。
