# 第三阶段 · 隔离验证入口

所有入口只用于本地合成研究。运行时从本仓第二阶段的 `mcp.verify` 核对第一阶段插件树及干净工作区，直接加载随产品提供的 Python 模块。不要把研究脚本加入插件目录、服务进程或产品缓存。无模型、用户媒体或外部服务依赖。

## 复跑

在具有产品研究分支的 Linux 检出中，确认本地可读取 CP04 对照对象。缺少时仅取指定提交。无需切换检出。

```sh
git cat-file -e 6466eebe6b618598b6e1a8c33a34f2d33ed62dbe^{commit} || git fetch --no-tags origin 6466eebe6b618598b6e1a8c33a34f2d33ed62dbe
cd research/visureach-system-evolution/phase-3
export PYTHONHASHSEED=0
python -B -m unittest discover -v
python -B bench.py --rounds 5
python -B threads.py
```

本机使用 Python 3.12.14、NumPy 2.5.5、opencv-python-headless 5.0.0.93、Pillow 13.0.0、Node 24.22.3、FFmpeg 与 ffprobe 7.1.5，支持 libx264、FFV1、`-/filter:v`。前三项 Python 包与[上阶段环境](../phase-2/requirements.txt)一致，不需要语音、下载或模型资产。换版本后应重新测量。若源摘要不同，先查构建和编码参数。精确计数断言只针对本机短片。所有正式入口均在临时目录创建和销毁数据。

## 比较边界

- [overlap.py](overlap.py) 在单线程研究进程中给现有 `research_bridge.research` 注入只读视图和可选投影。只编译已核对 SHA-256 的 CP04 第 198–238 行，用当前基线的全局依赖执行，不加载整份历史模块。五臂依次为原算法、仅投影、加帧对、再加图、两层微小缓存。所有臂执行相同输入校验。目录、源与栅格绑定在本次新建的可信合成快照，不能据已有缓存自签可信。进程级临时替换由上下文退出恢复，不能并发改写同一模块。
- [pipeline.py](pipeline.py) 由 `index_video.main` 驱动。原算法臂走原始 `scan`。候选臂保留原始选帧、PNG、序列、提名、收据读取与全局合并。只在研究进程替换分窗调度。目录独占，取消令牌由研究脚本发出。没有接管宿主信号或进程锁。
- [bench.py](bench.py) 每轮轮换首臂，每臂新子进程。三窗响应按完整 JSON 字节摘要比较，冷、热及五臂共享同一临时索引和路径。串并行建库逐项比较 catalog、index、wave、窗口收据、全部分析 PNG 和 manifest。manifest 忽略四个输出位置和另作断言的复用计数。重启用同一输出目录与新 Python 进程。最后执行取消和工作线程故障。输出为本地汇总行，原始记录不进 Git。
- [threads.py](threads.py) 另建四轮冷对照，分别在默认和显式单线程 OpenCV 下比较原始串行及双槽。每一轮都对照第一轮基线做同样的全量摘要检查。
- [test_entry.py](test_entry.py) 启动未经修改的 Node MCP。将真实落盘结果与相同目录的研究计算加上相同分页逐字段比较。真实工具继续负责回查、原图、区域、裁图、验证和新会话隔离。研究计时不包含这段 MCP 验证，也没有把跨请求内存缓存接入生产。
- [test_overlap.py](test_overlap.py) 覆盖无帧、全局回退、空隙、跨界、全片、方向、损坏、权限、驱逐与重复。 [test_pipeline.py](test_pipeline.py) 用非零起点变帧率片强制后窗先完成，并检查失败、恢复、校验及缺少末帧时长。该组仅为调度测试，两臂都用 2 秒窗。计时两臂均为原始 30 秒。

结论、成本分母、已知局限和四仓对应关系见[交接](../../../docs/research/visureach-system-evolution/phase-3/handoff.md)。
