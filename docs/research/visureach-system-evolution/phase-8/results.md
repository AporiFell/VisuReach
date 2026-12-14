# 第八阶段 · 已知 PTS 直达归因

**MEASUREMENT INADEQUATE · 保持 HOLD，继续以 audit 为参照。** 历史超支可复算。当前共享环境里，同一包在两个位置执行，空目录与重启的波动都足以使 50 ms 判断失去精度。无法确认候选回归，也没有证据宣告异常消失。

## 决策与导航

| 范围 | 观测及决定 |
|---|---|
| [计划与停止规则](plan.md) | 仅 dsh-visureach 研究分支。先只读核对历史，再运行新 H1。没有复跑第七阶段 94 次 |
| [A · 旧数据审计](measurement-audit.md) | 复算 94 条成本与六格判定。空目录多 141.82 ms，重启多 9.37 ms。四对空目录的均差 97.2625 ms，开片贡献 94.7225 ms。没有历史开片内部分段 |
| [B · A/A](aa-repeatability.md) | 32 次，两个独立 A。空/重启配对差标准差 240.56/209.11 ms。两层均未过闸。后置解析错误完整保留，离线复核通过，标为开发诊断 |
| [C · 直接执行链](direct-path-decomposition.md) | 36 次，仅 A。建库走 index_video.py，重启命中仍查时钟和重解。未见变更 worker 进入。包装差异过大，不以探针值替代主指标 |
| D · A/C | **未执行，0 对**。两层的估算对数均超过预先规定的 24 对上限，且试跑有后置错误。候选首图、核源、全程、资源和失败率均无新估计。未改动 50 ms 预算 |
| [E · 完整系统](full-system-performance-map.md) | 按当前合成分母的新增空间排 L2、L1、L3、L4。重复字幕提取与已知帧时钟存在不同类型的重复。独立核源必须保留 |
| F · 后备方向 | [媒体获取](acquisition-optimization-proposal.md)及[ASR](asr-profiling-proposal.md)均为方案。经典 H1 无下载和语音。没有实测网络瓶颈或模型路由收益 |
| [路线与回退](roadmap.md) | 唯一建议是[在可控调度下校准 H1](next-experiment.md)。未启动，不以优化单项代替完整验收 |

## 版本与宿主

开始时本地和原远端 research/visureach-system-evolution 均为 [b7c48ba74ee45c24687582dc8589345f0abda2e0](https://github.com/AporiFell/dsh-visureach/commit/b7c48ba74ee45c24687582dc8589345f0abda2e0)。没有混入 main、独立任务或其他候选。原 [Phase 7 交接](../README.md)保持原状。以下均为本地私有 Linux stdio。两份包都叫 local-dsh-video-observer-0.6.0.tgz，不能用名称认定身份。

| SHA-256 或提交 | A | C，仅核对旧安装和源码 |
|---|---|---|
| Git 源 | `88d7bfed8f00f789d9249eb2f57b89075ee62c41` | `459ac68276af6b6b4d2435c730c163340dcd6bb9` |
| 包字节 | 424382，`79304613ab6b1dd1c7c0065fd49dcb7e34fc5d1da35e9e9e7ef7d207cdf7b85f` | 424441，`30a5f45aa456215ae6fcab6b396b39b1a29d9c8449dc49f21556e15df411fbed` |
| 安装 212 文件清单 | `b3874588a44e924cecfd3c0650245c464b55e4b64067e4cd92d2b26e23665678` | `40650e2b8f9f2f515bc5498fe870a3af61844903082dec236c51bf720ec45a60` |
| python/evidence.py | `59b679838995da4b2e06ab2c10adef16bc58f64610eae257bc56076aaea77416` | `8967365d5e8f2bac789a2f5aafe21628bbad78e4408f301c88f5765ec239b326` |

实际入口 `instance/node_modules/@local/dsh-video-observer/video_observer_offline060/mcp_stdio.js` 同为 `7032856bb4d5d29dda13db89241d5a5c9b88b9d3d9664aa6651f73fd5e402673`。index.js 同为 `df22917091bbe9deed0aec08ca09e6b4a2cd87047f157d23f9a53f0c915ee65b`。0.6.0 的 32 工具表规范化摘要 `580fd5d45ee316ad6386727928e33b7d3cfc270cd490188335b259eb0ddd8fc0`。旧两份包重算清单，A1、A2 和诊断 A 按[第六阶段锁](../phase-6/replay.json)逐项核对且执行后再次匹配。构包为固定 Git archive、npm 离线 pack 及本地 install，禁生命周期脚本。未使用任何线上发布包。

Codex Cloud，Debian 13 x86_64，内核 6.18.64，Xeon Platinum 8573C，CPU 配额 400000/100000，内存 17179869184 B。Node 24.22.3、npm 11.19.1、Python 3.12.14、NumPy 2.5.5、Pillow 13.0.0、opencv-python-headless 5.0.0.93、FFmpeg/ffprobe 7.1.5-0+deb13u1、Tesseract 5.5.0。新旧宿主摘要字段相同。安装共享解释器与工具链，配置路径按臂独立。没有依赖变更的观测，未逐次取系统动态库摘要。无独占、锁频、清页缓存或特权操作。

## 素材和证据

新种子 826041，独立生成一份合成 FFV1，v:0、384×216，PTS 为 3000、3050、3200、3250、3300、3500、3550、3600、3700、3750、3800、3850，时基 1/1000。全部新请求使用同一路径和同一修订，原第七阶段材料仅供历史诊断。制片时另走完整顺序 RGB 解码核对 12 帧，产品仅请求第 1 号帧。两条路径共用 FFmpeg 实现。每条证据只支持该时点的原图完整性，不能推定其他时点、动作、首次出现或连续时长。

| 项目 | SHA-256 |
|---|---|
| 源文件 | `5d324b7c4b8c26f52b0fcc4bc416f0d60407d7f87ea9612320a6470176462ed0` |
| 探测包表 | `66dcab0523f855ab3b28fb4b97ee39fdbd1fe42dcf8123b44f2a6647851547a2` |
| 帧 1 RGB | `61476895c036703eaef5980fefbac736ca882e23aa65f960d8db05cc8f015b95` |
| 原图与重新解码 PNG | `3a7e8d895ef1bdc42a9d1cc0321ab92fe9dcf742b6107ad0c108d0577294a210` |
| 交付附件 | `d74e40305e58c94f9b9beedd666e8e099c918529045747d930a14c9837a0a105` |

原图和附件保留不同字节摘要，解码后尺寸和 RGB 逐次一致。A/A 重读失败行以及诊断行均用最终脚本核对。开片和目标、父引用、源 PTS、PNG、附件及 claim_verify 语义限制没有退化。客户端能继续追加观察，没有做真实 Agent 判断测试。

## 复核方式和退出状态

代码固定版本依次为 [冻结计划 62a5143](https://github.com/AporiFell/dsh-visureach/commit/62a5143dea353cb16d420203d1859bac462b8160)、[第一次采集代码 a3daa45](https://github.com/AporiFell/dsh-visureach/commit/a3daa4581b94dfd2beaa9b217bcd9761040ebfae)、[诊断 0b5100f](https://github.com/AporiFell/dsh-visureach/commit/0b5100f2c53ad05dd148dc8c92d45e55c14635dc)、[离线核对和表格 c733b91](https://github.com/AporiFell/dsh-visureach/commit/c733b916677a35b38a78409df58831f7c4f3c7ec)。第一次采集版本是事后保留的原脚本，计划在计时前提交。使用完整 Git 历史和上述 Linux 环境，从产品仓根执行，保持 Python 断言启用。仅看已发布数字只需标准库，不会启动产品。

```sh
S=research/visureach-system-evolution/phase-8
python "$S/stats8.py" --published
```

现有私有目录仍在时，用以下命令做只读核对。历史程序需要原始同批次目录，按固定摘要拒绝其他批次。第二条读取现有合成证据和探针。无原始文件时只能独立复算已发表的配对表，不能从哈希恢复历史内部时钟。

```sh
export PYTHONDONTWRITEBYTECODE=1
python "$S/history.py" /tmp/vr7
python "$S/stats8.py" /tmp/vr8-local/data
node --check "$S/probe.mjs"
```

如另行复核方法，以下为新私有目录的等价采集命令，使用同一已暴露种子，属于开发回放。只使用前阶段的函数，不调用旧主程序。本次使用的根是 /tmp/vr8-local/data，解释器为 /workspace/.venv-visureach/bin/python。首次 aa 继承已有 npm 通知设置，profile 关闭更新提示，两者构包都使用离线模式。另行仅调用 fixture 复造一次，输入清单与源摘要逐字节一致，未启动产品。重放时间、运行摘要和路径相关字节会有差异。不要提交工作目录。没有自动 A/C 或后续实验。

```sh
set -e
umask 077
export PYTHONDONTWRITEBYTECODE=1 npm_config_update_notifier=false
out=$(mktemp -d)/data
python "$S/direct.py" "$out" aa
python "$S/direct.py" "$out" profile
python "$S/stats8.py" "$out"
```

原 aa 退出 1，32 次退出后的读账错误，无重测。profile 退出 0，36 次完成。两批所有 Node 退出 0。诊断前修正读账脚本，两次在日志未写完时试读分别因条数不足退出 1，未触发任何采集。完整数据的历史核查、私有统计、公开表格复算、Node 语法及 Python 解析均退出 0。缺失 whisper 滤镜，未执行 ASR。没有测试新 C、付费模型、真实下载、跨平台安装、DSH、自主 Agent、正式影子、BM02 或 BM03/AKS。

### 私有收据定位

下表仅记位置和 SHA-256。临时盘可能随环境回收。原始媒体、安装包、账本、日志、逐次原始输出未进 Git。三个文本摘要均为上面对应 Python 命令的标准输出。

| 文件 | SHA-256 |
|---|---|
| /tmp/vr7/measured/rows.jsonl | `1d2691d0762d14e4be3df68d6ed076d207a072657a0bdda0469ba6ec7c3be9fe` |
| /tmp/vr7/judged.json | `fd5aac5d6bbf1e26d4fa8a284d70d67a11becd5041219d70d44421edaf1dc67f` |
| /tmp/vr7/costed.json | `e4e4cf0b57b936cec98b74b22175ba6b851f9cf12da240a8ca29c2f38dd2e1f9` |
| /tmp/vr8-local/data/input.json | `6dd81a35af9a485b9f94bd0f0ebd60616f70b0e2819b6242d6cd268f0a600992` |
| data/aa/run.json | `09ad98347f6a201505050a94fd0badcf07798884ab81721aa5ad8fcbf94e8199` |
| data/aa/rows.jsonl | `1afa7720af87f154e457bc4b31f32a8470f8a4db71b509f9ade356d5d10ff297` |
| data/profile/run.json | `c45fddf97cfa5945f2840ee18229b4c69a752177c51332ea11b2f96936cd1199` |
| data/profile/rows.jsonl | `7bb42750dd232f665d4c083cefd28ea1c96d28039772e71587168031eca656a7` |
| `data/profile/*/*.probe` 按路径字典序串接 | `b6d74c74611e16c4b84ffa0287178e65259b0a271310db4e55a0f1562984e27d` |
| history.txt | `996cc06b8f5d89863a80ea9c0c36d6620a8bb1479ba3b79971064eaefe363c82` |
| stats.txt | `e0838c0995c0ac1c4df25a9816190f141763e4bcc5d379c1ab4de71d25902914` |
| published.txt | `c216583fe0580b52e0bc1dc9321f4c68b3ab4cedaedbfee27faf881dcbcf0f5a` |

相对路径从 /tmp/vr8-local 计算。每个阶段下按轮号和代码保留 .count、.stderr 与对应缓存，裸入口没有 .count。执行次序见两份分组报告及 run.json。结论仅限本次环境。
