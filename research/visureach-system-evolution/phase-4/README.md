# 第四阶段复跑 · 按问题选择观察

离线开发验证。运行现有 MCP stdio，客户端只对自制临时源有权限。未向插件添加工具、修改默认配置或要求 Agent 遵循研究顺序。

## 版本和环境

使用同一父目录下的四个 Git 工作树。按[交接表](../../../docs/research/visureach-system-evolution/phase-4/handoff.md)的 SHA 选择版本。下述命令从包含四仓的目录运行。若已有其它版本，请新建独立工作树并保留原检出。脚本要求 PrediLoom、EvidenWeft 为对应干净版本。产品只使用审计插件和原第二阶段的夹具、客户端代码。

本轮使用 Linux、Python 3.12.14、Pillow 13.0.0、NumPy 2.5.5、opencv-python-headless 5.0.0.93、Node 24.22.3、FFmpeg/ffprobe 7.1.5、DejaVuSans-Bold.ttf。rc.5 对照复用第二阶段夹具，另需 FFmpeg flite。使用已装好这些依赖的 Python，子进程取同一解释器。无需模型服务、GGML、媒体下载或凭据。

```sh
set -e
d=docs/research/visureach-system-evolution/phase-4
r=research/visureach-system-evolution/phase-4
out=$(mktemp -d)
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0
(cd PrediLoom && python -B -m unittest discover -s tests && python -B -m unittest discover -s "$r")
(cd EvidenWeft && python -B -m unittest discover -s tests && python -B -m unittest discover -s "$r")
(cd "dsh-visureach/$r" && python -B -m unittest discover -v)
python -B "dsh-visureach/$r/exercise.py"
python -B "dsh-visureach/$r/trials.py" --detail --repeats 5 > "$out/trials.jsonl"
python -B "EvidenWeft-Archive/$d/check_local.py" "$out/trials.jsonl"
python -B "EvidenWeft-Archive/$d/test_local.py" "$out/trials.jsonl" -v
```

快速查看一轮用 `python -B "dsh-visureach/$r/trials.py"`。不带 `--detail` 的摘要无法供逐项复核。不要提交本地 JSONL、媒体、图片、日志或缓存。每个任务独立启动 Node、建立索引和目标。五轮依次轮换起始策略。不要并行跑计时对照。

- [lab.py](lab.py) 核绑定和真实工具表，生成源，独立核对媒体。只指定临时缓存及解释器、解码器路径，保留默认目的门槛和紧凑返回。
- [trials.py](trials.py) 按任务调用独立建议器，或执行固定取样。夹具答案不传给规划器。每个视觉批次核对交付行、原图、来源和时钟。按结果分别检查直接引用。失败终止该次试验，不把异常记录成零候选或已解。
- [exercise.py](exercise.py) 实测工具说明、增量区域前置条件、结果回读、原始与派生证据根，以及主动重看。
- [test_entry.py](test_entry.py) 覆盖真实默认入口、配置关闭、混合时间点、首帧前缀、有限否定、冲突与缺失依赖。独立于汇总脚本。

## 可选的只读集成线

以下命令从同一个四仓父目录继续，使用上一段新建的临时目录。只读取原三仓指定历史对象。若已具备对象可省去 fetch。保持各工作树为独立、干净的 detached 检出。

```sh
compare="$out/compare"
mkdir -p "$compare"
for spec in dsh-visureach:9b3a8d97fe67678a9011972bb0f298f8e5470bbf EvidenWeft:323df669bb806984e18c25b3a75756504d646491 PrediLoom:9e212088c930bce2e02d24ef74dbc337ab0a0726
do
    repo=${spec%:*}
    sha=${spec#*:}
    git -C "$repo" fetch --no-tags origin "$sha"
    git -C "$repo" worktree add --detach "$compare/$repo" "$sha"
done
python -B "dsh-visureach/$r/discovery.py" "$compare"
EVIDENWEFT_PATH="$compare/EvidenWeft" PREDILOOM_PATH="$compare/PrediLoom" \
    node "$compare/dsh-visureach/video_observer_offline060/verify_ic01.mjs" \
    "$out/new-ic01-verification" "$(command -v python)"
(cd "$compare/PrediLoom" && python -B -m unittest discover -s tests -p 'test_ic01_possible_worlds.py' && python -B -m unittest discover -s tests -p 'test_pl04_retrieval.py')
(cd "$compare/EvidenWeft" && python -B -m unittest discover -s tests -p 'test_ic01_attribute_inventory.py')
```

上游 verify_ic01.mjs 会重建其输出目录，务必只传入新建临时目录下未使用的子目录。它用宿主替身测动态注册及会话隔离，另启真实 MCP 复核静态入口。[discovery.py](discovery.py) 通过 rc.5 真实 MCP 查询需求、实测范围和权重，显式把一个建议点交给原图核验。这些调用不计入主对照。未安装 npm 包，也未运行真实 Agent。
