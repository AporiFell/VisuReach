# QCSF-5 · 统一宿主、观察与上下文

[宿主](host.py)直接调用未修改的 [QCSF-4 执行器](../aks-l-qcsf4/engine.py)，在决策提供者和它之间插入工作预留与上下文披露。算法可以被逐个启用、关闭或替换。 [统一演示与交互入口](integrated.py)调用实际适配器和[真实 VisuReach stdio](live_mcp.py)，不使用归档结果作为在线输入。预定轨迹只检验执行，不声称有模型自主选择能力。

## 三个独立账本

| 账本 | 准入与收费 | 不应推断 |
|---|---|---|
| Discovery | `calls`、请求的本地 `candidates` 配额；可选 `samples`、`features` 按适配器声明的点数、帧问对等保守工作量预留，整个批次须能放下才执行；有限额但未声明时拒绝。 | 这是请求量控制。复用不退款，不是实际解码/编码次数、物理算力或内存限额。MCP overview 演示按元数据页大小记账，不含产品冷索引成本；性能实验可用更严格的声明。 |
| Observation | `observations` 对明确请求的回查逐次扣费，包括失败。必须命中合格的 `(call_id,id)`。独立原图读取和证据核验成功后才有该候选的回执。 | 新提名不检查原图。AMR 返回建议范围，发现阶段的网格和特征消耗不等于观察；若要看 AMR 建议的源帧，仍须显式回查。本版未提供独立裁剪或隐式精细取图接口。 |
| Context | `context_bytes` 为**累计**向提供者披露的规范 JSON 编码字节（UTF-8、排序键、ASCII 转义、不含换行），包括重复的视图、参数、摘要、历史和 PNG 的 base64；`context_images` 对每次显式披露的已核验图像计张数。 | 不计提供者自己发出的动作、宿主私有账本和传输封装，不是 tokenizer 成本或 GPU 限制。原图已取得不等于模型已看见；重复披露须再扣上下文，不再扣观察预算。 |

`report["view"]["history"]` 是宿主私有完整记录，每个调用独立存原意见、置信读数、局部拒绝、合格候选和回执。新结果只追加，不做跨算法删除、分数统一或自动替换。 `addresses` 只按**这一个任务、修订、时钟和流**下的精确 `(ordinal,pts)` 建关联索引，指回全部意见与已有核验；它不会把多次提名当作多个证据根。 `UNKNOWN` 可以与先前获得的原图共存。撤权时 Q4 的遮蔽优先，不能通过地址索引或披露日志取回旧记录。会话结束释放内存和临时产品工作区，工作区内的证据 ID 不是对外长期票据。

模型默认收到近期简表（算法、查询、局部状态、错误、候选 ID 与已观察 ID），若剩余空间不足按整条历史缩短并显式记 `omitted`，不改变私有原始记录。向 `disclose` 指定 `details` 才会展开指定调用的参数与公开原始算法输出（包括规划建议、精确时间、测量和候选出处，不含宿主验证票据）；`images` 仅接受已核验且仍获授权的引用。每轮都重新检查权限。基本视图或请求的内容已放不下时，停止并报告不足，不通过隐藏的第二条输出通道继续发送。不上下文不意味着删除。错误、未采样、未命中和局部排除都不支持“目标不存在”。

## 可运行入口

从本目录运行。需要 Python 3.12、Node、Git 工作树中的原版插件、FFmpeg/FFprobe、NumPy、Pillow 以及产品所需 OpenCV；演示使用隔离安装的 `opencv-python-headless==5.1.0.95`。运行期间禁用字节码写入，避免修改有严格工作树核验的外置包。用实际环境设置下列路径；不去下载模型或素材。

```sh
export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
python -B -m unittest -v test_host
python -B host.py --smoke
python -B integrated.py --demo --enable overview,delta
# EW、PL 是已核定的外部源码目录，AKS 为含固定 frame_select.py 的目录。
# WEIGHTS 为 QCSF-1 所需的本地锁定模型目录。
python -B integrated.py --demo --enable overview,delta,amr,ew,prediloom,aks,qcsf,events \
  --ew "$EW" --pl "$PL" --weights "$WEIGHTS" --aks "$AKS"
```

- [13 个单元测试](test_host.py)覆盖预算分别耗尽、零上下文、同址冲突与并发、错误来源、拒绝后不失旧凭据、暂停披露时撤权、伪造/缺失凭据、未授权路径、同任务重复使用等。模拟的算法或凭据只在单元测试中。
- [实际宿主回归](smoke.json)：2.4 秒、12 帧的本地生成视频；先 overview 取 4 个地址，再核验并披露第一张原图，随后扩充为 6 个地址。两次提名指回同一张图，第一次独立核验未丢失；还用外部 FFmpeg 重读 RGB 核对字节。两次调用、一次原图、一次图片披露、5 个视图合计 14,244 字节。来源核验成功仍要求独立语义审查。
- [八能力实接](integrated-demo.json)：相同短片，指定的八次调用包含实际原图与上下文、PrediLoom 规划（建议 EW 与 AMR，不自动执行）、AKS、AMR、格点变化、事件、EW 和 QCSF。发现侧适配器在同一八点网格只探测一次时钟、启动一次取样解码、加载一次 CLIP、图像编码 8 次并命中 16 次；两条文字编码，48 帧问对。MCP 独立启动与原图核验另计，不从发现缓存发证。11 个视图、一次图像披露。最终为 `UNKNOWN`，不把一张原图当作问题已解。此记录只验接线，不能从一次总时间外推出吞吐收益。
- `--enable` 显式给出允许的能力；缺依赖时不会偷偷改用历史提名。可只启用 `overview`，也可用 `--no-observer` 关闭整个 MCP 观察通道。 `--cold` 是适配器内部不复用的对照，不重置 OS 页缓存。统一演示默认串行；并发由宿主另通过 `parallel_safe` 申明，不能凭模型要求绕开有状态执行器的串行保护。

## 面向后续研究的决策接口

交互使用 JSON Lines，模型看不到 Python 主机对象。每读一条视图才发送一个动作。以下为已跑过的**固定协议例子**；真实提供者可按信息缺口选择或停止，不需发起这里的全部调用：

```sh
python -B integrated.py --jsonl --enable overview,delta <<'JSON'
{"calls":[{"algorithm":"overview","query":"overview","limit":4,"gap":"no chronology","expect":"addresses"}]}
{"inspect":[{"call_id":"c1","id":"0"}],"gap":"no original","expect":"verified original receipt"}
{"disclose":{"images":[{"call_id":"c1","id":"0"}]}}
{"calls":[{"algorithm":"delta","query":"{\"grid\":8}","limit":4,"gap":"missing changes","expect":"change candidates"}]}
{"disclose":{"details":["c2"]}}
{"stop":"UNKNOWN","reason":"One verified original is insufficient."}
JSON
```

最后只附协议关闭标记；不向模型泄出完整私有账本。使用 Python API 时，受信宿主可获得完整报告，按调用重新绑定 `(task_id,source,scope,query,call_id)`；不得直接把报告当成模型下一轮输入。稳定入口为 `Runtime(task, algorithms, authorize=guard, verify=verifier, image=loader, costs=reservations, limits=Limits(...)).run(provider)`，`provider=None` 返回 `BLOCKED`。协议的观察与停止沿用 [Q4 约束](../aks-l-qcsf4/INTERFACE.md)。

只允许受信操作员通过 `--jsonl --media 文件 --root 已授权目录 --sha 预先核定的SHA256` 指定**完整授权、单视频流且视频流序号为 0** 的不可变本地素材；三项必须齐备。示例的整文件白名单和代次检查不是生产身份、撤销与租约服务。禁止把模型指定的任意路径带入 CLI；不让提供者替换媒体、授权根、验证器或模型。宿主回调和算法均为可信、仅输出可公开数据的代码；程序不提供恶意插件隔离。真实项目接入时，`authorize` 还必须连续判断任务授权、修订和范围，任何撤权都需停用会话。不同版本（例如独立的 rc.5 字幕通路与该基线的 0.6.0 产品）之间不共用时钟、授权或证据票据。
