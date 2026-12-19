# Shared-04 · 离线产品集成检查点

[产品插件使用说明](../../../video_observer_offline060/docs/SHARED04.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [RESULTS.md](RESULTS.md) · [完整计量表](results/TABLES.md) · [CHECKPOINT.json](CHECKPOINT.json)

以 [Shared-03 78c402c](https://github.com/AporiFell/dsh-VisuReach/commit/78c402cb3aa24ed50a52065d89efbbeb21331202) 为基线，集成分支为 `research/visureach-shared-04`。正式测量的可执行代码来自 [994526a](https://github.com/AporiFell/dsh-VisuReach/commit/994526a13e8d3fcf534314bea3b934f69a45e9b3)。本目录封存同一版本的验证程序、结果和配置。工程集成验收通过，资源架构冻结。语义 QA 尚未执行，QCSF-6 **PARTIAL**。

原有离线插件按原配置运行。显式开启 `sharedExecution` 后，查询计划未知时默认使用 B。确定任务要做全片 DACF 时可选 F，保留扫描 Gray 时选 G，需要顺序兼容路径时选 D1。没有输入视频白名单。部署使用仓库根包，无需本目录或历史实验结果。

## 无媒体核对

在本目录使用 Python 3.12 标准库。请保留 Git 原始行尾。以下命令没有视频和网络依赖。

```bash
python -S -B checkpoint04.py
python -S -B test_checkpoint04.py -v
```

默认校验固定版本、运行时清单、所有发布记录、时序、增量、原图与失败计费，重建表格和 Pareto 前沿并比对检查点。负对照覆盖时钟、帧序、摘要漂移、漏边、复用、预算、假核验和少计失败解码等情况。`--write` 只用于维护者在复核原始记录后重新生成检查点。

## 带媒体复跑

Linux x86-64，AMD EPYC 9V74，Python 3.12.16，Node.js 24.24.0，npm 11.21.3，Git 2.56.1，Debian FFmpeg 与 FFprobe 7.1.6-0+deb13u1。需要 libx264、FFV1、Bash、tar、taskset 与可读的进程统计。包记录故障注入调用 `/usr/bin/ffmpeg`。使用完整 Git 检出，保留基线对象。请在新的 Python 环境安装 [requirements.txt](requirements.txt)。其中 psutil 用于计量。

|输入|固定版本或文件名|
|---|---|
|[EvidenWeft](https://github.com/AporiFell/EvidenWeft/commit/323df669bb806984e18c25b3a75756504d646491)|`323df669bb806984e18c25b3a75756504d646491`|
|[PrediLoom](https://github.com/AporiFell/PrediLoom/commit/9e212088c930bce2e02d24ef74dbc337ab0a0726)|`9e212088c930bce2e02d24ef74dbc337ab0a0726`|
|[历史 Video-MME 三份原件及校验值](../uro-10/README.md)|#298 `4ZK-m01XSQ8.mp4`、#381 `GWNzRtKzIRA.mp4`、#644 `EVBCLAaflaw.mp4`|
|[H04 首次入组回执](results/H04.jsonl)|`1sTQOxXFO44.mp4`，固定归档版本 `ead1408f75b618502df9a1d8e0950166bf0a2a0b`|

外部仓库均为无本地改动的固定版本。原片由操作员在获授权的私有目录提供。本仓库不分发视频、图片、签名下载地址或用户路径。

```bash
umask 077
export Q5_EW=/absolute/clean/EvidenWeft
export Q5_PL=/absolute/clean/PrediLoom
export MEDIA=/absolute/private/authorized/media
export P=/absolute/private/new-output
python -m pip install -r requirements.txt
# Optional acquisition only if authorized and H04 is absent
# python -B holdout04.py "$MEDIA"
bash replay04.sh
```

[replay04.sh](replay04.sh) 需要仓库外尚不存在的 P 目录，以及可写的父目录。会在 P 中打包、解包并检查实际依赖文件，另建临时基线工作树生成 H04 顺序对照。仅在核查通过后继续用安装包执行合成控制、宿主测试和 7 次真实任务。新结果写在 P 中。新数据的墙钟、CPU、内存、块 I/O、解码器预读和 Pareto 集允许变化。源、查询输出与独立原图必须对齐。

- 只复跑 H04 顺序基线及控制组可用 `CHECKS_ONLY=1 bash replay04.sh`。无需另三份原件，每次使用新 P。
- 正式自然任务用逻辑 CPU 5–8，合成控制可用 0。机器拓扑不同时可设置 `JOINT_CPUS` 和 `CONTROL_CPU`。只将测量依赖装在虚拟环境，使用额外安装目录时通过 `SHARED_SITE_PACKAGES` 指定。
- [validate04.py](validate04.py) 是外部黑盒客户端，使用标准 `tools/list` 与 `tools/call`。单源调试可将 `SHARED_PLUGIN` 指向已解包的 `video_observer_offline060` 后执行 `python -B validate04.py "$MEDIA" 644 F`。该命令向标准输出写一条结果，不覆盖封存记录。

## 记录索引

|文件|内容|
|---|---|
|[joint.jsonl](results/joint.jsonl)|完整自然任务、每轮时间、全结果摘要、计量和证据摘要|
|[fallback.jsonl](results/fallback.jsonl)|两种 VFR 的融合与 D1 完整请求|
|[H04-oracle.json](results/H04-oracle.json)|在未改动基线运行 [oracle.py](oracle.py) 的顺序结果|
|[controls.jsonl](results/controls.jsonl)|[产品对照](controls04.py)、错误注入和旧工具兼容|
|[scope.json](results/scope.json)|[排除边界、分页、目录迁移和 AKS-L 契约](scope04.py)|
|[lifecycle.json](results/lifecycle.json)|[宿主授权、并发、取消与卸载](lifecycle04.mjs)|

后续工作从 AKS-L 正式验收、模型 CoT 和学术测试集评估接续，不以本次工程通过替代语义验收。
