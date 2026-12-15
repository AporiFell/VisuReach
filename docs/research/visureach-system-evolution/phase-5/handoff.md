# 第五阶段交接 · VisuReach 可靠性

**同一段视听内容只交换字幕轨序，就会改变检索答案。** 在原审计基线、0.6.1 和 rc.5 的真实 stdio 上，两种语言始终都在片中，首轨从英文换到中文后，`Save` 与 `保存` 的命中数由 1/0 变为 0/1。rc.5 执行 auto 时，区间内只要有首轨字幕，关键词零命中也会返回字幕通道。向用户报告时，应保留实际通道、轨序、已查区间和未查范围，不能从空结果推断整片没有相关内容。

[端到端矩阵](matrix.md) · [工具表、哈希及逐项结果](observed.json) · [复跑命令](../../../../research/visureach-system-evolution/phase-5/README.md) · [第四阶段交接](../phase-4/handoff.md) · [第二阶段交接](../phase-2/handoff.md)

## 结果怎样使用

- 本地索引按内容和配置区分。同字节异名可以复用，同名换成不同字节并明确重开会重新建立。正常取消或宿主截止后没有完成清单，原内容重试成功，再开命中。损坏文件换成完整文件也能恢复，旧内容仍留下 1 个检查点目录。工作目录清理、检查点保留、成品保留和网络重复请求应分别验收。
- rc.5 真实 stdio 静态 42 项，测试宿主初始动态 12 项。显式 classic 仍自报 0.6.0，实际有 33 项。用户可调能力应以当前入口的实际清单和参数为准。
- PTS 7000 的原生 PNG 与重解 SHA-256 一致，stdio 附件摘要不同但逐像素一致。原图修订验证通过。原图加裁剪后的修订为混合范围，产品仅核父图，研究脚本另核裁剪像素。两次语义均需独立复核。

## 版本、入口和产物

2026-12-14 UTC 先核对四仓 origin 的 `research/visureach-system-evolution`，均与[第四阶段](../phase-4/handoff.md)一致。Cloud 默认工作区分别在独立的 work 分支且干净。保留原检出，在产品仓附加工作树中完成本次新增内容。

| 原仓 | 进入第五阶段的远端 SHA | 本次处理 |
|---|---|---|
| dsh-visureach | `0f7bcc76b103dc1061158ccfccd20e828da4c254` | [第五阶段测试 4a55267f4f6c68eae906e3c490d46803b74d0c10](https://github.com/AporiFell/dsh-visureach/tree/4a55267f4f6c68eae906e3c490d46803b74d0c10/research/visureach-system-evolution/phase-5) 和本文所在的报告提交 |
| PrediLoom | `92ba4128f3ffb2a328408923cefff536b4d17df1` | 只读，保留原研究头 |
| EvidenWeft | `44bb951d51fbf0de272376a2d13255f0f52adc73` | 只读，保留原研究头 |
| EvidenWeft-Archive | `b5062da5353084a6aa518ad736d2e37ffe4491e5` | 只读，CP04 仅作历史参考 |

| 代号及源码 | 插件 Git 树 | 本次实际入口与范围 |
|---|---|---|
| T · [v0.6.0 标签所指 2f17ed1264834245d5c634ecf30baaf47f4996d4](https://github.com/AporiFell/dsh-visureach/tree/2f17ed1264834245d5c634ecf30baaf47f4996d4/plugin) | `042988e533dbb4a3c4afd947ab16d9fc857bc922` | `plugin/mcp_stdio.js`，离线清单、开片和字幕冒烟 |
| A · [原审计 88d7bfed8f00f789d9249eb2f57b89075ee62c41](https://github.com/AporiFell/dsh-visureach/tree/88d7bfed8f00f789d9249eb2f57b89075ee62c41/video_observer_offline060) | `e96d93da65894ae874970df38c42c74f0abcd8a1` | 在研究工作树验证同树后运行。真实 stdio、直接测试宿主、本地模拟流 |
| M · [0.6.1 主线 b961c696e121abcf7bd72f7f55fea20b4922d655](https://github.com/AporiFell/dsh-visureach/tree/b961c696e121abcf7bd72f7f55fea20b4922d655/video_observer_offline060) | `32c2032fc00ea2bedd71e205717af52933dfaae8` | 单独只读检出。真实 stdio、直接测试宿主、清单解析 |
| R · [0.7.0-rc.5 源码 9b3a8d97fe67678a9011972bb0f298f8e5470bbf](https://github.com/AporiFell/dsh-visureach/tree/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060) | `3893ff5268ae9f69bd6bd15975630997eb85f1e3` | 单独只读检出。默认 IC-01 静态 stdio、classic 清单、动态测试宿主、模拟流、官方 IC-01 验证和文字 worker |

A/M/R 的 stdio 使用 `node video_observer_offline060/mcp_stdio.js`。直接测试宿主调用同目录 `index.js` 的 `apply`。R 开启 IC-01 动态配置，显式绑定 [EvidenWeft 323df669bb806984e18c25b3a75756504d646491](https://github.com/AporiFell/EvidenWeft/tree/323df669bb806984e18c25b3a75756504d646491) 与 [PrediLoom 9e212088c930bce2e02d24ef74dbc337ab0a0726](https://github.com/AporiFell/PrediLoom/tree/9e212088c930bce2e02d24ef74dbc337ab0a0726)。T/A/M 使用自带算法。源码入口文件 SHA-256、两份引擎的 Git 子树和安装状态见 [observed.json](observed.json) 的 `sources`。摘要文件本身 SHA-256 为 `29a439c9dafe7ebf76fd0bd4a19e27afdef7d0411ab39fb0ca8ee48f278b416a`。

**安装产物。** [v0.6.0 发布元数据](https://api.github.com/repos/AporiFell/dsh-visureach/releases/tags/v0.6.0) 的 Release ID 为 458166704，附件 `local-dsh-video-observer-0.6.0.tgz` 为 410812 字节，声明 SHA-256 为 `a78ac889b5bccc2a795a63b420884587ca6e8651c3aaccaccfc215678c48602e`。带注释标签对象 `2198105c9260d238f0867e41aa6e097146fc3f66` 解引用到 T。本轮未下载复算附件、安装 npm 包或安装到 DSH。所有行的安装实例和安装后摘要均未取得。T 与 A 的部分入口字节相同，插件树仍有差异。M 与 R 也只能分别作为固定源码对照。

## 检查、失败和未覆盖项

| 本次运行 | 结果及分母 |
|---|---|
| 本阶段脚本 | **37/37** 组断言通过。T 2、A 11、M 10、R 14。包含预期失败响应、测试宿主、一次官方 IC-01 套件及一组模拟识别时标，不能换算成产品能力通过率 |
| 0.6.1 源码测试 | [installation.test.mjs](https://github.com/AporiFell/dsh-visureach/blob/b961c696e121abcf7bd72f7f55fea20b4922d655/tests/installation.test.mjs) 2/2。仅覆盖清单、模块、图标、语言资源解析 |
| 第二阶段选跑 | 9 项契约加 3 项真实本地入口，12/12。未重跑依赖 PocketSphinx 的语音对照和网络下载正控 |

首轮 14 组试跑有 6 组因新脚本传入重复的通道参数中止。受影响的是标签和主线冒烟、A/R 的轨序与边界。将预期通道与实际请求分开后同组 14/14，再扩展到最终套件。M 的最终检查包含更完整的轨序与时标用例。合成损坏报错、缺依赖、缺语言、正常取消和模拟滤镜失败在矩阵中仍按实际状态保留。

**历史单列。** 第二阶段真实 MCP 和 yt-dlp 自制片正控，以及空授权文件、副本权限与清理的分层检查见矩阵 D1–D9。[R 的历史说明](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/docs/ALGORITHM_BINDING.md)记载解包验证。[verify_media.mjs](https://github.com/AporiFell/dsh-visureach/blob/9b3a8d97fe67678a9011972bb0f298f8e5470bbf/video_observer_offline060/verify_media.mjs) 用直接测试宿主，本轮未执行。`verify_ic01.mjs` 本轮包含真实 stdio，未执行 Whisper。CP04 Windows 的良性写失败恢复只保留历史出处。未把这些结果互相替代。

## 留给第六阶段的交接

1. 若另获授权做安装验收，先固定分发渠道、安装包字节、安装后入口、实际工具表、运行时与操作系统。优先核对真实宿主的取消反馈、临时资料生命周期、Windows OCR，以及支持 whisper 滤镜和获准 GGML 的本地词时标。
2. 若评审检索体验，沿用双轨换序对照，分别展示下载请求语言、实际首轨、查询时间域和实返通道。保留边界与零命中的差异。界面和契约仍待决策。
3. 目录、网络、正常重定向、授权和日志边界只保留静态审阅及高层建议。实际部署覆盖、异常中止回收、重复下载、真实登录、多音轨、长片和并发负载继续未验。未知项不计通过。

本次只提交可公开的原创合成测试、说明和脱敏摘要。无媒体、凭据、会话日志、私人路径或模型调用记录。未改产品行为、公开契约、既有指标和分母。未调用付费模型 API，未运行私有 B0。BM02 正式观察和 BM03/AKS 继续暂停。止于第五阶段。
