# MIE-01 · A0/A1 受控验收

2026-12-13 UTC · 工作基线 [d4a7f08](https://github.com/AporiFell/dsh-visureach/commit/d4a7f080cabbc7ee1b6687ff57f3a5bbac9a3715) · 独立研究分支 research/mie-01-a0-a1

**保留原版 npm rc.5。** A0 已在锁定 Linux 环境复刻两条原版工具路径。FSE 最新第三阶段研究尚无五项共同签认记录，本轮没有在产品上启用候选影子。四层均无可验收的安全净收益。没有修改主线、产品、插件参数、默认选轨回退、原有七阶段状态或其他研究分支。

| 验收对象 | 决定 | 依据 |
|---|---|---|
| A0 原版行为 | **PASS**（限定范围） | 独立 MCP 和官方 DSH 自定义本地 profile 均实际执行，6 个区块、84 份 rc.5 交付一致。原版重启、源修订、升级与控制分支可复现。未覆盖 Windows、冷盘及用户桌面环境 |
| A1 探测复用 | **BLOCKED** | 原版可重建探测信息，跨请求快照与权限代次未签认 |
| A1 原始字幕复用 | **BLOCKED** | 首轨、缺轨与重下载结果已固定，独立表征和原料父引用未签认 |
| A1 字幕解析复用 | **BLOCKED** | 旧 auto 和关键词未中边界已复刻，新解析产物的证据与失效契约未签认 |
| A1 原帧复用 | **BLOCKED** | 精确时标和像素已复核，租约、撤销、跨进程恢复及附件再交付边界未签认 |

### 交付对照

| 项 | 归档及实际状态 |
|---|---|
| 1 原版行为冻结 | [A0 报告](a0-a1/A0.md)及[预登记](a0-a1/PILOT.md) |
| 2 原件、环境和依赖 | [逐文件锁](a0-a1/receipts/environment.json)、[官方 DSH 依赖锁](a0-a1/host-lock/package-lock.json)。临时目录离线 npm ci 再安装 669 包，锁文件一致 |
| 3 双宿主 | [真实 DSH 驱动](a0-a1/host.mjs)、[采集器](a0-a1/baseline.py)、[MCP](a0-a1/receipts/mcp-schemas.json)及[DSH](a0-a1/receipts/dsh-schemas.json)初始输入。相同请求经过不同宿主，未把本地元数据适配器计为推理 |
| 4 影子方案 | [隔离、候选控制与统计草案](a0-a1/SHADOW.md) |
| 5 四层结果 | [L1](a0-a1/layers/01-probe.md)、[L2](a0-a1/layers/02-subtitle-raw.md)、[L3](a0-a1/layers/03-subtitle-parse.md)、[L4](a0-a1/layers/04-original.md)分提交。均为设计和测试条件，候选执行 0 次 |
| 6 原始数据 | [60 个进程](a0-a1/receipts/pilot.jsonl)、[双 Agent 请求](a0-a1/receipts/pairs.json)与[预跑排除原因](a0-a1/setup/README.md) |
| 7 统计和置信界 | [原版统计](a0-a1/receipts/summary.json)、[复算程序](a0-a1/summarize.py)。每格 n=6，p95 仅描述最大值。中位数范围及假设见报告，候选比值界为 null |
| 8 资源 | A0 报告第 3、4 节及逐进程 CPU、RSS、I/O、文件实际占用与退出时间。候选清理、竞争及重复计算率未测 |
| 9 权限和证据 | [独立 MCP 控制](a0-a1/receipts/mcp-checks.json)、[真实 DSH 控制](a0-a1/receipts/dsh-checks.json)、[检查器](a0-a1/verify.py)。自制回环媒体，未访问外站媒体 |
| 10 失效与回滚 | 原版在同址换修订和 rc.3→rc.5 后均重建绑定。没有实施候选，四层故障回滚、共享任务取消和恢复尚未试验。八步回滚见影子设计 |
| 11 FSE | [依据、五项待签认请求和回归责任](a0-a1/COORDINATION.md)。未冒充批准或代发消息 |
| 12 验收 | 本页与[机器状态](a0-a1/STATUS.json) |
| 13 未决 | 实际策略撤销竞争、多进程崩溃和物理峰值、强制资源额度、跨平台和真实部署、候选端到端效应与统计功效 |
| 14 建议 | 先完成 FSE 逐项签认及适用宿主复核，冻结独立样本和预算后仅考虑 L1。未获充分证据前不放行任何层。无需更改用户观察方式 |

[运行命令](a0-a1/README.md)。本轮没有跨会话候选、ASR 缓存、模型、A2/B/C、正式 BM02 或 BM03/AKS、合并或发布。后续工作等待单独协调与指令。
