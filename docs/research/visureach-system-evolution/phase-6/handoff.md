# 第六阶段交接 · VisuReach 架构选择与实施

**选择保守演进，按操作加载依赖。** 经典安装包查询字幕后取首图并核源，空缓存中位时间从 2.052 秒降至 1.786 秒。全查这段开发片的 8 帧及指定元数据，从 4.735 秒降至 4.078 秒，CPU 时间下降 36.16%。已知 PTS 直接读图没有稳定收益，重启后反而多用约 22 ms。没有证据支持把全量开片、原有测量或独立规划器一起迁移。

[三方案九项对照](architecture.md) · [计量结果和负例](measurements.md) · [RFC 和隔离原型](rfc.md) · [复跑方法](../../../../research/visureach-system-evolution/phase-6/README.md) · [独立验收设计，未执行](acceptance.md) · [第五阶段](../phase-5/handoff.md)

## 实际变更

[worker 与入口检查 459ac68](https://github.com/AporiFell/dsh-visureach/commit/459ac68276af6b6b4d2435c730c163340dcd6bb9) 是唯一产品改动。修改 [python/evidence.py](../../../../video_observer_offline060/python/evidence.py) 中依赖和特征配置的加载位置。字幕与 OCR 无需视觉测量栈，裁图只加载 Pillow，帧对仍用原协议，语义检索按需加载图像依赖。每次操作仍是独立进程，没有新守护程序、跨请求缓存、工具、模型调用或默认规划路径。

正常环境中的源绑定、第一字幕轨、时间边界、过滤和分页、授权检查、原图、派生父链和修订沿用原实现。既有经典入口没有 auto。本次没有把 rc.5 的 auto 回退或严格相交规则移植回去。禁用第三方包的独立 worker 诊断中，部分请求从启动失败变成按操作完成或报告缺依赖，见[测量末节](measurements.md)。完整产品仍要求视觉依赖。

| 独立提交 | 范围 |
|---|---|
| [5121630](https://github.com/AporiFell/dsh-visureach/commit/512163078be2bd80923d7f10e91afffcf281e4ef) | 本地打包、临时离线安装和逐文件比对 |
| [39342b0](https://github.com/AporiFell/dsh-visureach/commit/39342b0cf8dc39e162322e274f6c995449450655) | 两种停点与直达负对照、三种 rc.5 配置、成本和独立复算 |
| [4c85efa](https://github.com/AporiFell/dsh-visureach/commit/4c85efab15f0fc991894013aeaa25aec5a023968) | RFC 与只在试验端运行的证据历史重放 |
| [997fb91](https://github.com/AporiFell/dsh-visureach/commit/997fb91559906b4cc385ed2113f9e5cf0d25bf48) | 补测关闭 site 的依赖边界 |

## 版本与安装身份

2026-12-14 UTC 先核对四仓工作树和 origin 的 `research/visureach-system-evolution`。Cloud 默认 work 分支均干净，保留原检出。产品另用研究工作树在第五阶段头线性续作，未切换到 0.6.1 或 rc.5 基底。

| 原仓 | 进入第六阶段的远端头 | 处置 |
|---|---|---|
| dsh-visureach | `a330f740f03fedf641248209c31a5d778c4c4ef9` | 实施与本报告，原审计提交为其祖先 |
| PrediLoom | `92ba4128f3ffb2a328408923cefff536b4d17df1` | 独立规划核心，只读比较 |
| EvidenWeft | `44bb951d51fbf0de272376a2d13255f0f52adc73` | 试验端使用第四阶段有限帧证据对象，原仓只读 |
| EvidenWeft-Archive | `b5062da5353084a6aa518ad736d2e37ffe4491e5` | 只读留存边界，未创建外部附件 |

从完整提交的 Git 导出用根清单重建两个私有 `@local/dsh-video-observer@0.6.0` 安装包。同名 `local-dsh-video-observer-0.6.0.tgz` 分处独立目录。各安装 212 个文件，逐字节对应各自导出，入口为安装目录内 `video_observer_offline060/mcp_stdio.js`。两次独立打包的包摘要和安装清单均一致。

| 身份 | 原审计包 audit | 研究候选包 candidate |
|---|---|---|
| 源提交 | `88d7bfed8f00f789d9249eb2f57b89075ee62c41` | `459ac68276af6b6b4d2435c730c163340dcd6bb9` |
| 插件 Git 树 | `e96d93da65894ae874970df38c42c74f0abcd8a1` | `3ab0ddd45badd4cc913182ca11a0706f5ea39953` |
| tgz 字节 | 424382 | 424441 |
| tgz SHA-256 | `79304613ab6b1dd1c7c0065fd49dcb7e34fc5d1da35e9e9e7ef7d207cdf7b85f` | `30a5f45aa456215ae6fcab6b396b39b1a29d9c8449dc49f21556e15df411fbed` |
| 安装清单 SHA-256 | `b3874588a44e924cecfd3c0650245c464b55e4b64067e4cd92d2b26e23665678` | `40650e2b8f9f2f515bc5498fe870a3af61844903082dec236c51bf720ec45a60` |
| Python 和 vendor 联合身份 | `8aa810d0c8e8063cfa592dc631b7365fe09fcddad7b6d8dd76a6509dab003890` | `a00e1bd13706bcd4856b6384ce405de0fd9662c4a9a428c51141bc83ea0fbc23` |

安装清单为包根相对路径到各文件 SHA-256 的字典，用 `json.dumps(hashes, sort_keys=True).encode()` 再取 SHA-256。[replay.json](replay.json) 中 packages 另列安装入口和 worker 摘要。vendor/P2_24 的 Git 树均为 `6cf2bd78d3041df8eb15153549004419f46a9c88`。依 [EW tree_identity](https://github.com/AporiFell/EvidenWeft/blob/44bb951d51fbf0de272376a2d13255f0f52adc73/benchmark/run.py#L25-L29) 实算的两份联合身份均与 B0 不同。未跑私有 B0，未改算法基准、历史分母或安装要求。

保留[第五阶段版本表](../phase-5/handoff.md)和[各入口身份](../phase-5/observed.json)。重跑标签 `2f17ed1264834245d5c634ecf30baaf47f4996d4`、同审计插件树的第五阶段检出、0.6.1 `b961c696e121abcf7bd72f7f55fea20b4922d655` 及 rc.5 `9b3a8d97fe67678a9011972bb0f298f8e5470bbf` 源码。rc.5 指定 EW `323df669bb806984e18c25b3a75756504d646491`、PL `9e212088c930bce2e02d24ef74dbc337ab0a0726`。这几处的源码测试不等于其分发产物验收。历史 v0.6.0 发布附件声明 410812 字节，未在此下载或安装。未安装真实 DSH 宿主或向 npm 发布。

## 核查结果

本机 Debian 13 x86_64，Linux 6.18.64，Xeon Platinum 8573C，cgroup 配额相当于 4 核、16 GiB。Node 24.22.3，npm 11.19.1，Python 3.12.14，NumPy 2.5.5，OpenCV headless 5.0.0.93，Pillow 13.0.0，FFmpeg / ffprobe 7.1.5，Tesseract 5.5.0 eng。共享机器，未锁频或隔离调度。

| 检查 | 本次结果和边界 |
|---|---|
| 历史对照 | 第五阶段 37/37 组断言，完整摘要 SHA-256 仍为 `29a439c9dafe7ebf76fd0bd4a19e27afdef7d0411ab39fb0ca8ee48f278b416a`。0.6.1 安装清单测试 2/2 |
| 依赖与真实入口 | worker 5/5。七组 MCP 检查分别比较旧源码与候选源码、两份本地安装与候选源码。均一致。候选源码另过正常取消和截止后恢复。实际工具表摘要与第五阶段相符，经典 32 项，rc.5 静态 42 项 |
| 性能回放 | 144 次，6 轮同片重复，非 144 个独立问题。查询、实际时钟、逐帧 RGB、核源状态与所选证据投影对齐。不能外推到真实 Agent、长片或多用户 |
| 深度方案验证 | EW 第四阶段测试 6/6。两片内存重放保留旧视图。都能在 5750 见绿，一片在补查后确认最早 5250，遮挡片即使查完仍未知。二者均无法确认实际保存 |

[检查摘要](checks.json) SHA-256 为 `796dadf68193a186c73e43cac061ebc8a55b99b2aec897121bfbe55685378598`。[回放样本](replay.json) SHA-256 为 `5e8aa6ef84c35cf396d7df3020f55e3e30cab9847dc5ded258150ca0f1e1cc07`。未提交媒体、模型、安装包、缓存、原始轨迹、私人目录或凭据。

未调用付费模型 API。BM02 正式观察、BM03/AKS 继续暂停。没有变基、强推、修改 main、合并、PR 或 Release。独立验收仍为[未执行设计](acceptance.md)，工作止于第六阶段。
