# 第二阶段交接 · 多模态证据与最小原型

**语音称“文档已保存”，同一时段的原始画面仍显示草稿。** 两组合成片都保留了这项冲突。另一个片段的字幕和状态标记一致。三例对“是否按下保存按钮”和“数据是否真正写入”都返回未知。画面中的状态、陈述的内容和背后的动作分别判断。

[运行命令与依赖](../../../../research/visureach-system-evolution/phase-2/README.md) · [逐版本核查](versions.md) · [证据 RFC](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md) · [回看选择](https://github.com/AporiFell/PrediLoom/blob/32b714f9f0ffa9a6f89299c5b5404017e070b24f/docs/research/visureach-system-evolution/phase-2/routing.md) · [资料边界](https://github.com/AporiFell/EvidenWeft-Archive/blob/8aed6dc51911551c2ba3eaf04abeb435c8124f1c/docs/research/visureach-system-evolution/phase-2/provenance.md) · [第一阶段交接](../phase-1/handoff.md)

## 复跑

在产品研究分支，按上方运行说明备好依赖，进入 `research/visureach-system-evolution/phase-2`。

```sh
python -B run.py
python -B -m unittest discover -v
```

每一行对应一个合成场景。要逐项追溯，可加 `--detail`。要隔离语音时标假设，可另加 `--simulate`，此时语音文本由夹具给出。版本比较另用 `compare.py` 和 `download_check.py`，按运行说明指定两份只读对照。未安装或验收 npm 产物。

## 工作范围与入口

2026-12-13 核对四个 origin 的 `research/visureach-system-evolution`，依次从以下第一阶段交接点建立独立工作树。保留 Cloud 默认检出与既有工作。只新增研究代码、测试、RFC 和复现说明。

| 仓库 | 父提交 | 第二阶段交付 |
|---|---|---|
| dsh-visureach | `3e165cfcd69232e7bdd3a8bac7a70cb63f22bb6a` | 本文、源码边界、隔离 CLI 和测试。此次版本由本文件所在提交确定 |
| EvidenWeft | `130cc68fc23d750a9fbc909ea5e81b8a558f9c41` | [RFC、Schema、独立检查器](https://github.com/AporiFell/EvidenWeft/blob/9ee5cbd27ae686872eb65fb6af805c694d465053/docs/research/visureach-system-evolution/phase-2/rfc.md) |
| PrediLoom | `c99431418cfa947c8409f06cea1cecae5a7d54cf` | [按通道缺口选择观察](https://github.com/AporiFell/PrediLoom/blob/32b714f9f0ffa9a6f89299c5b5404017e070b24f/docs/research/visureach-system-evolution/phase-2/routing.md) |
| EvidenWeft-Archive | `f40de29501bc74c3196a9112233593a2467c574d` | [可复核信息与暂存边界](https://github.com/AporiFell/EvidenWeft-Archive/blob/8aed6dc51911551c2ba3eaf04abeb435c8124f1c/docs/research/visureach-system-evolution/phase-2/provenance.md) |

原型 [run.py](../../../../research/visureach-system-evolution/phase-2/run.py) 经 [mcp.py](../../../../research/visureach-system-evolution/phase-2/mcp.py) 启动仓内 `node video_observer_offline060/mcp_stdio.js`。检查 Git 插件树、工作区、initialize 和 tools/list 后在受限临时输入目录开片。只为测试设置独立缓存、Python 和 FFmpeg 路径并关闭结果压缩，保留观察目的校验。插件与审计 SHA `88d7bfed8f00f789d9249eb2f57b89075ee62c41` 完全同树。

```mermaid
flowchart TD
  Q[文档状态查询] --> S[明确检索字幕]
  S -->|字幕提供有效线索| P[按源时间选取原图 PTS]
  S -->|未找到相关陈述| A[明确请求产品 ASR]
  A -->|本次缺少 Whisper| C[独立 PocketSphinx 或标记模拟]
  C -->|同源、相关且时间交叠| P
  P --> V[交付原图、重解核验及 RGB 对照]
  V --> M[读取夹具状态色标]
  V --> O[同帧 OCR 及父引用]
  M --> R[对照文本与状态，保留一致、冲突或未知]
  O --> D[单列文字和引擎分值]
```

[contract.py](../../../../research/visureach-system-evolution/phase-2/contract.py) 把工具尝试、观察、线索和推断分开。字幕有条目但不匹配、成功检查为空、缺轨、缺依赖、工具失败和未查是不同状态。只认单文档的有限肯定或否定模板。省钱、其他文件、提问和不明确陈述不触发断言比较。只在同源且名义区间交叠时建立肯定或冲突关系。仅有容差交叠仍未解。不把不同通道的分值相加。

## 时间复核和实际观察

[夹具生成器](../../../../research/visureach-system-evolution/phase-2/fixtures.py) 产生四秒 640×320、16 帧的 FFV1 合成画面、单声道 16 kHz PCM 和内嵌 SRT。使用本地 flite 合成英语，画面有状态标记和逐帧位置变化。测试开发样本没有进入评测库。独立 ffprobe 读取视频解码帧与音频、字幕的整数包 PTS、时基和持续时间，另核对生成参数、全量 RGB 和 PCM。三条封装流在本机均为 1/1000。以下区间为源秒，取半开边界。

| 场景 | 视频 / 音频 / 字幕首 PTS | 字幕区间 | 独立 ASR 句区间 | 回看 PTS 与 OCR | 判定 |
|---|---|---|---|---|---|
| zero | 0 / 0 / 0 | [0, 2.750) | [0.660, 2.220) | 1500，DRAFT | 语音与色标冲突 |
| shift | 5000 / 5625 / 5375 | [5.375, 8.125) | [6.285, 7.845) | 7000，DRAFT | 语音与色标冲突 |
| indicator | 0 / 0 / 0 | [0, 2.750) | 未查，字幕已定位 | 1250，STORED | 字幕与色标一致 |

另有 lead 单测，三轨首 PTS 为 5250 / 5000 / 5375。容器起点 5 秒与视频起点 5.25 秒不同，产品字幕起点仍与独立包的 5.375 秒一致。额外单测覆盖非均匀帧时标、1/90000 和 1/48000 时基。没有据此声称完成真实 VFR 长片验证。

- **语音定位。** PocketSphinx 5.0.4 英语解码器在两片都识别出 `I saved the document`。原始词帧含首尾，句区间取第 66 至 221 帧，tick 为 1/100 秒，末帧加一后映射。目标词 saved 的第 80 至 136 帧分别映射到 [0.800, 1.370) 和 [6.425, 6.995)。后者加的是音频首包 5.625 秒。语音 guard 250 ms 是原型检索假设，不代表实测识别精度。两次是同一合成发言在不同时间轴上的对照。
- **原图与 OCR。** 在交叠区间取离中点最近的实际帧。用 `delivery_request` 取得图片，`claim_verify` 独立重解，`frame_ocr` 读同一整数 PTS，`evidence_reference` 回查产品引用范围。首次用附件 SHA 绑定 OCR 失败。核实 [attachPng](../../../../video_observer_offline060/index.js#L466-L489) 会去掉部分 PNG 块后，分别保存原生 PNG 与附件摘要，验证原生 SHA 和附件逐像素一致性。OCR 与视觉只有一个根。色标判读只适用于约定的合成区域。
- **rc.5 对照。** 显式 auto 在两片的 [0.875, 3) 和 [5.875, 8) 先选择区间内的无关字幕，关键词结果均为零。独立语音结果证明此处空命中不能排除目标词。该分支的 ASR 裁切验证另取每片两段，实际执行 seek、atrim、asetpts，分别与全解 PCM 的 [0, 40000) 和 [4000, 40000) 样本逐字节一致。仅识别输出用模拟 SRT，原始局部起点 800 或 550 ms，加裁切起点后均回到同片的同一目标词时刻，截断上界为 2.500 或 8.125 秒。模拟滤镜失败保留 failed。**没有执行 FFmpeg Whisper 推理**。
- **下载。** 只在本机回环服务提供自制零起点片，实际执行默认 MCP 拒绝、显式授权下载、yt-dlp、文件摘要复核和下载后的字幕查询。格式头空文件保持原样，临时副本被清理。另以本地注入执行器验证 0600、副本开关与 subtitleLanguages 参数。未使用账号、外网媒体或真实外站授权。

## 复核结果与限制

Linux，Node 24.22.3，Python 3.12.14，FFmpeg/ffprobe 7.1.5，Tesseract 5.5.0 eng，其他依赖见 [requirements.txt](../../../../research/visureach-system-evolution/phase-2/requirements.txt)。在新 venv 安装依赖后 `pip check` 通过。

| 验证 | 本次结果 |
|---|---|
| 产品研究目录 `python -m unittest discover -v` | 13/13，包括 9 项契约与 4 项入口测试。曾把找不到 OCR 可执行程序误作抛错，实测 worker 返回 dependency_missing。改以独立的未安装语言对照验证程序实际返回 failed |
| 详细收据与检查器 | 本地对照模式 3 条，模拟模式 3 条，6/6 通过。两种模式各 7 种错误变体全部被拒绝。每批第三条都由字幕定位 |
| 两份只读对照脚本 | `compare.py` 和 `download_check.py` 均成功。模拟 SRT 不计入识别结果 |
| 算法与规划仓 | 各自仓根 `python -m unittest discover -s tests` 分别 2/2、25/25 |
| 归档 | 在内存复核结构投影，仍有来源和引用字段，未上传或保留原始记录到 Git。没有新增独立发布数据 |

本机构建的合成 SHA-256 如下。不同编解码器、语音或字体版本可能改变字节。复跑时应核查时钟及独立解码，不要沿用旧收据。

| 输入 | SHA-256 |
|---|---|
| zero | `2446c26d3a09c7c7ba3175b9e74061b1f42139e8b4caa95c357b1a8126bacc07` |
| shift | `9fb3bacd1ca5c5ff93a1f12bec06390707762ab730defeadc5b25c8ae22115a3` |
| indicator | `7a17c1b113d8ed36e9faad4e8e51ebbfe29a5c5a067eb8d7881c2eed79dbfa97` |

**交接边界。** 本机 FFmpeg 未带 whisper 滤镜，未配置 GGML。未验证真实 Whisper 时间误差、Windows OCR、多语言/多轨选择、外站下载、长片间断时钟、真实界面语义或独立准确率。若继续复核第二阶段，应保留这批对照并单独绑定支持滤镜的构建和获准模型，再对相同 PCM 样本查词时标。不得把对照引擎的成绩记给产品 ASR。未重跑私有 B0、未调用付费模型，BM02 正式观察及 BM03/AKS 继续暂停。止于第二阶段。
