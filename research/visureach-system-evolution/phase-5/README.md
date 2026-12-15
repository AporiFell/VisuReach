# 第五阶段复跑 · 本地可靠性

[交接与版本](../../../docs/research/visureach-system-evolution/phase-5/handoff.md) · [矩阵](../../../docs/research/visureach-system-evolution/phase-5/matrix.md) · [本次摘要](../../../docs/research/visureach-system-evolution/phase-5/observed.json)

仅使用新建临时目录内的合成开发素材。测试阶段不启动下载服务，不访问媒体网站，不接收媒体或凭据参数。历史下载正控见[第二阶段交接](../../../docs/research/visureach-system-evolution/phase-2/handoff.md)，不在此套件中执行。

## 准备

本次使用 Linux、Node 24.22.3（内置 SQLite）、Python 3.12.14、NumPy 2.5.5、opencv-python-headless 5.0.0.93、Pillow 13.0.0、DejaVuSans-Bold.ttf、FFmpeg 与 ffprobe 7.1.5（flite、FFV1、libx264）、Tesseract 5.5.0 和 eng。使用已装好这些依赖的解释器。无需 Whisper 模型、PocketSphinx、yt-dlp 或模型服务。

从包含三个同名原仓的目录运行。产品用本文所在研究提交，保留第二阶段源码以及原审计提交的 Git 对象。另备五个干净的只读工作树。已有这些版本时直接在下一段传入各自目录即可。准备步骤只需从对应原仓获取缺少的 Git 对象，不切换原工作区。

```sh
set -e
r=dsh-visureach/research/visureach-system-evolution
out=$(mktemp -d)
prepare_vr5_tree() {
    repo=$1
    name=$2
    sha=$3
    git -C "$repo" cat-file -e "$sha^{commit}" 2>/dev/null || git -C "$repo" fetch --no-tags origin "$sha"
    git -C "$repo" worktree add --detach "$out/$name" "$sha"
}
prepare_vr5_tree dsh-visureach tag 2f17ed1264834245d5c634ecf30baaf47f4996d4
prepare_vr5_tree dsh-visureach main b961c696e121abcf7bd72f7f55fea20b4922d655
prepare_vr5_tree dsh-visureach rc5 9b3a8d97fe67678a9011972bb0f298f8e5470bbf
prepare_vr5_tree EvidenWeft ew 323df669bb806984e18c25b3a75756504d646491
prepare_vr5_tree PrediLoom pl 9e212088c930bce2e02d24ef74dbc337ab0a0726
```

## 执行与判读

```sh
python -B "$r/phase-5/audit.py" --tag "$out/tag" --main "$out/main" \
    --rc5 "$out/rc5" --ew "$out/ew" --pl "$out/pl" > "$out/observed.json"
node --test "$out/main/tests/installation.test.mjs"
(cd "$r/phase-2" && python -B -m unittest -v test_contract \
    test_mcp.Baseline.test_caption_routes_without_speech \
    test_mcp.Baseline.test_track_absence_and_boundary \
    test_mcp.Baseline.test_leading_audio_and_failed_ocr)
```

- [lab.py](lab.py) 绑定干净 Git 源树，复用第二阶段客户端、合成器和独立解码。标签目录为 `plugin`，其余为 `video_observer_offline060`。显式指定 Python、FFmpeg、独立缓存、媒体目录及 rc.5 两个引擎。每次启动真实 Node stdio 都执行握手、查表及退出检查。工具表 SHA-256 取原顺序工具数组的 `json.dumps(tools, sort_keys=True, ensure_ascii=False).encode()`，含描述与参数。
- [audit.py](audit.py) 逐项核对双轨顺序、时标、重开、完整性、观察修订和派生关系。`compact` 保留默认预览并回读完整字段。为复核逐项响应，`smoke/order/boundaries/evidence/no_ocr/ocr_retry` 明确用 `compactEvidence=false`。保留观察目的要求。工具返回与本次临时账本分开检查。由临时目录上下文收尾，禁止将本地缓存或原始输出并入摘要。
- [recovery.mjs](recovery.mjs) 用最小 Node 测试宿主执行产品 `index.js` 的 `apply`、已注册的 `video_open.execute` 和标准信号。等待索引进入暂存阶段再取消，另用新缓存和宿主 75 ms 截止信号。时限与生产默认无关。若已完成才发信号或另因报错，测试失败。截止时暂存目录数可随机器变动。独立于 Python 客户端的 90 秒等待上限。
- [extras.py](extras.py) 检查缺依赖、模拟流、取消恢复，调用第二阶段的 `whisper_contract` 验证真实裁切与模拟 SRT。官方 `verify_ic01.mjs` 会重建输出目录，只传入临时目录中新建的专用子路径，所有原始输出留在临时环境。没有调用 `verify_media.mjs`。
- 主命令逐项向标准错误写测试名与状态，标准输出仅为结构化摘要。检查失败记入 `failed` 并返回非零，其他独立检查继续。绑定或夹具错误会停止整次试验。先对比检查名集合、源树和实际通道，再看数值。合成文件、PNG、工具表及运行时依赖的哈希只对具体字节有效。升级环境后按独立时钟、像素和收据重算，保留差异。
- 后两条命令分别检查主线的清单和模块解析、第二阶段的契约与本地回归。这两组单独计数。复跑后可用 `git worktree remove` 逐一回收本次准备的干净临时工作树。只保留已审查的摘要。
