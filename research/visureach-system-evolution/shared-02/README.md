# Shared-02 · 统一媒体访问与任务级执行

仅供隔离研究使用；不安装或修改默认插件。基线 [Shared-01 `ec798614`](https://github.com/AporiFell/dsh-VisuReach/tree/ec798614d1b558e570fc8d537f32de6faefa6025/research/visureach-system-evolution/shared-01)，QCSF-6 继续 **PARTIAL**。沿用 [Shared-01 检查点](../shared-01/CHECKPOINT.json)、[架构](../shared-01/ARCHITECTURE.md)、[结果](../shared-01/RESULTS.md) 和 [逐轮表](../shared-01/results/TABLES.md)。

[研究报告](RESULTS.md) · [执行边界](ARCHITECTURE.md) · [逐轮计量及 Pareto](results/TABLES.md) · [Checkpoint](CHECKPOINT.json)

## 复现

将 [EvidenWeft `323df669`](https://github.com/AporiFell/EvidenWeft/commit/323df669bb806984e18c25b3a75756504d646491) 检出到独立目录并保持干净。0.6 插件树固定 `3ab0ddd45badd4cc913182ca11a0706f5ea39953`。依赖和本地授权约束继承 [Shared-01](../shared-01/README.md)；研究端脚本不联网或下载模型。不要用替代转码文件代替来源。完整原片尺寸、CRC、SHA 可查 [URO-10](../uro-10/README.md)；本目录不含媒体、原图、内容及临时令牌。以下命令在本目录运行，使用单独主机时段。

```bash
umask 077
export Q5_EW=/absolute/clean/EvidenWeft
export Q5_PL=/absolute/clean/PrediLoom  # Optional pin 9e212088c930bce2e02d24ef74dbc337ab0a0726
export MEDIA=/absolute/private/authorized/media
export P=/absolute/private/new-shared-02
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp"
source env.sh
python -B controls02.py
python -B ../shared-01/checkpoint01.py
taskset -c 1-4 python -B mcp_test02.py "$MEDIA" 298 "$Q5_PL" > "$P/mcp298.json"
python -B bench02.py "$MEDIA" 644 D0,D1,D1,D0 --rounds 1 --limit 260 > "$P/644-proof-abba.jsonl"
python -B bench02.py "$MEDIA" 381 D0,D1,C0,CD,E0,E0,CD,C0,D1,D0 --rounds 10 --limit 175 > "$P/381-reverse.jsonl"
python -B bench02.py "$MEDIA" 298 D1,D0,C0,CD,E0 --rounds 12 --limit 175 > "$P/298-policy.jsonl"
python -B bench02.py "$MEDIA" 644 D1,D3,D2,D2,D3,D1 --rounds 10 --limit 270 --alt > "$P/644-retention-reverse.jsonl"
taskset -c 1-4 python -B seek02.py "$MEDIA" 298 > "$P/seek298.jsonl"
taskset -c 1-4 python -B seek02.py "$MEDIA" 381 > "$P/seek381.jsonl"
taskset -c 1-4 python -B seek02.py "$MEDIA" 644 --short > "$P/seek644.jsonl"
# Fresh, bounded archive holdout. Skip retrieval if the exact sealed asset already exists.
python -B heldout02.py "$MEDIA" > "$P/heldout-source.jsonl"
python -B bench02.py "$MEDIA" H02 D0,D1,D1,D0 --rounds 1 --limit 125 > "$P/H02-proof-abba.jsonl"
taskset -c 1-4 python -B native_batch_test02.py "$MEDIA" 381 --late > "$P/batch381-abba.jsonl"
taskset -c 1-4 python -B proof_attribution02.py "$MEDIA" 298 D0 > "$P/clock298-D0.jsonl"
taskset -c 1-4 python -B proof_attribution02.py "$MEDIA" 298 D1 > "$P/clock298-D1.jsonl"
taskset -c 1-4 python -B proof_attribution02.py "$MEDIA" 644 D0 --plan-only > "$P/clock644-plan-only.jsonl"
python -B summarize02.py "$P/644-proof-abba.jsonl" "$P/381-reverse.jsonl" \
    "$P/298-policy.jsonl" "$P/644-retention-reverse.jsonl" > "$P/TABLES.md"
python -B checkpoint02.py
```

`bench02.py`：监控用核心 0，工作进程和子进程用核心 1–4。每臂单独进程、任务命名空间及临盘目录，统一诊断开关，累计核验完成停点。保留自然暖页缓存，不清系统缓存；首次首轮样本不等于冷磁盘读取。超限时按采样 RSS 或墙钟停止，记录已完成阶段，不宣布完整请求完成。C→D 切换验证与任务自身已暴露状态绑定。随机区间在外部第 9 轮才按预定种子生成，不能反馈给此前的缓存决策。

`mcp02.py` 是研究宿主**显式启动**的 stdio 实验入口，接入实际冻结 0.6 的 `delivery_request` 和 `claim_verify`。不是修改默认工具注册；源文件、授权与任务由宿主在启动时赋予，模型接口不收路径。先测 `mcp_test02.py`，可用 `python -B mcp02.py "$MEDIA" 298` 启动。可选 --prediloom 使用同一 pin 的离线能力匹配；--batch 在私有 0.6 副本复用已有 nativeBatch，只改原图交付，ClaimVerify 执行不变。真实 Agent/QA 与语义评分器在本轮未运行，不计入已完成产品路径。
