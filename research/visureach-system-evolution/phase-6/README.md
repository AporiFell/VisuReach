# 第六阶段本地复跑

[结论和边界](../../../docs/research/visureach-system-evolution/phase-6/handoff.md) · [矩阵](../../../docs/research/visureach-system-evolution/phase-6/architecture.md) · [实验口径](../../../docs/research/visureach-system-evolution/phase-6/measurements.md) · [RFC](../../../docs/research/visureach-system-evolution/phase-6/rfc.md)

仅 Linux 和原创开发夹具。使用包含第二、五阶段辅助文件及第六阶段代码的产品研究检出，插件树须同 `459ac68276af6b6b4d2435c730c163340dcd6bb9`。从同级三个原仓的上级目录执行。需要 Python 3.12、NumPy 2.5.5、opencv-python-headless 5.0.0.93、Pillow 13.0.0、FFmpeg 和 ffprobe 7.1.5、flite、FFV1、DejaVuSans-Bold.ttf、Tesseract 5.5.0 eng、Node 24.22.3、npm 11.19.1、Git、tar。用已装好依赖的 Python。无需下载模型、视频或 npm 依赖。临时目录须可执行本地计数脚本。

## 准备独立只读版本

```sh
set -e
out=$(mktemp -d)
r=dsh-visureach/research/visureach-system-evolution/phase-6
prepare_phase6_tree() {
    repo=$1
    name=$2
    sha=$3
    git -C "$repo" cat-file -e "$sha^{commit}" 2>/dev/null || git -C "$repo" fetch --no-tags origin "$sha"
    git -C "$repo" worktree add --detach "$out/$name" "$sha"
}
prepare_phase6_tree dsh-visureach prev a330f740f03fedf641248209c31a5d778c4c4ef9
prepare_phase6_tree dsh-visureach rc5 9b3a8d97fe67678a9011972bb0f298f8e5470bbf
prepare_phase6_tree EvidenWeft state 44bb951d51fbf0de272376a2d13255f0f52adc73
prepare_phase6_tree EvidenWeft ew 323df669bb806984e18c25b3a75756504d646491
prepare_phase6_tree PrediLoom pl 9e212088c930bce2e02d24ef74dbc337ab0a0726
```

## 执行

```sh
python -B "$r/test_worker.py" -v
python -B "$r/verify_entries.py" "$out/prev" > "$out/source.json"
python -B "$r/packages.py" 459ac68276af6b6b4d2435c730c163340dcd6bb9 > "$out/packages.json"
python -B "$r/shadow.py" --state "$out/state" > "$out/shadow.json"
python -B "$r/replay.py" --state "$out/state" --rc5 "$out/rc5" \
    --ew "$out/ew" --pl "$out/pl" --rounds 6 > "$out/replay.json"
python -B "$r/summarize.py" "$out/replay.json"
```

- [进程检查](test_worker.py)用 CPython importtime 检查本次操作引入的包，另核对实际输出。不要在计时轮开启 importtime。
- [源码对照](verify_entries.py)导入第五阶段会话客户端、双轨生成和验证函数。独立进程退出后移走整个缓存目录，下一组以原路径创建空目录。这样可直接比较含路径的变化触发结果与内容引用。该哈希只在同次运行可比。[离线安装](packages.py) 从指定 Git 提交导出源树，根清单执行 npm pack，再在空前缀 npm install，禁网络和生命周期脚本。逐文件复核安装内容及其与源文件的一致性。未执行真实 DSH 安装或发布。
- [隔离事件回放](shadow.py) 在候选源码上跑两片，核对字幕、一次见证、补齐前缀和历史版本。只向当前进程输出可公开的离散状态。
- [固定调用](prototype.py)和[计量](replay.py)用相同的自制片、受限媒体根、单一调用者、工具参数和核源条件。每次以新进程启动真实 MCP。对照中实际工具失败、响应不一致、输入错误或清理失败即返回非零。标准错误报告进度，只有完整运行才产生最终样本。临时媒体、缓存、参数、账本、安装包和计数器随上下文清理。重复实验不要并行运行。
- [独立复算](summarize.py) 只依赖标准库。也可直接传入[已审查的样本](../../../docs/research/visureach-system-evolution/phase-6/replay.json)。输出顺序以 fields 为准，各格中位数、总耗时范围及同轮差值均可复算。不同机器无需复现同一毫秒数。未调用工具的耗时保留 null。
- [第五阶段版本回归](../phase-5/README.md) 须在 `"$out/prev"` 运行旧 audit.py 并按其说明传入标签、0.6.1、rc.5 与两份引擎。第二至五阶段有原插件树的明确约束，请保留检查。在本阶段新插件树直接运行那些旧脚本会拒绝，不要把旧源码对照改绑到候选。

复跑完成后可用相应原仓的 `git worktree remove` 回收此次新建的干净临时检出。请保留自己的原工作区及已有修改。
