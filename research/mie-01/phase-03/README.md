# MIE-01 第三阶段工程夹具

[计划与关键路径](PLAN.md) · [PCM 主实验](pcm.py) · [常驻进程对照](worker.py) · [验证与汇总](summarize.py) · [复跑比较](replay.py)

Linux x86_64，Python 3.12.14 标准库，系统 FFmpeg 与 FFprobe 7.1.5-0+deb13u1。无额外依赖、网络、产品导入或模型。PCM 为确定性合成宽带信号，不能代表语音，请勿播放。脚本使用临时目录并自动清理。请保留 Python 断言。以下命令从本目录执行。

仅验证归档并重算表格：

```sh
python3 -B summarize.py
```

在两个新建的临时文件中重测，确认与归档的非计时收据逐项相同：

```sh
results_dir=$(mktemp -d)
python3 -B pcm.py > "$results_dir/pcm.json"
python3 -B worker.py > "$results_dir/worker.json"
python3 -B summarize.py "$results_dir/pcm.json" "$results_dir/worker.json"
python3 -B replay.py "$results_dir/pcm.json" "$results_dir/worker.json" > "$results_dir/replay.json"
```

- [pcm-receipts.json](pcm-receipts.json) 含原始 SHA、时钟、完整参考摘要、无上下文对照及五对序列。每行请求保留 output 半开输出样本边界、valid 的源 PTS 与输出局部范围、padding 数量、缓存键、实际 FFmpeg 调用、wall_ns 与 cpu_us。receipt 是去掉 receipt、wall_ns、cpu_us、reference_sha256 后按 Python 排序紧凑 JSON 计算的 SHA-256。它只证明计算输入和输出记录可复核，不是产品授权收据。
- [worker-receipts.json](worker-receipts.json) 含故障与取消轨迹、冷启及常驻配对。allocation_ns 包括模拟分配和 LRU 操作，不代表模型加载。
- [replay-deltas.json](replay-deltas.json) 为独立复跑的计时与原收据索引。相同脚本、相同 FFmpeg 构建下应复现源、时钟、内容和计数。构建、滤镜、寻址或读入批次改变时可能导致原始收据不同，须先调查并单列结果。不可调整真值迁就新结果。

本目录只供隔离工程研究，不作为 DSH、MCP 或运行时依赖。没有采集、保存真实音频或字幕。
