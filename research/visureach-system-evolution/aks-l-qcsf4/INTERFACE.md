# 观察调度接口：谁能决定什么

[engine.py](engine.py) 负责执行和边界检查，不替 Agent 选择算法。它没有默认路由、内置语言模型、统一分数或跨算法删除接口。宿主把**可调用**能力传给执行器；[目录](registry.py)中的其他项目不因此获得调用权。

## 立即试跑

在本目录使用 Python 3.12。默认示例只读公开 Apollo 第一个问题的 QCSF-3 固定投影，无需外部模型、视频或额外依赖。标准输出每行是本轮视图，标准输入每行回一个 JSON 动作；最后一行的 `final` 是完整报告。也可交互执行，读完一轮再发下一轮。

```sh
python -B -m unittest -v test_engine
python -B engine.py <<'JSON' | python -c 'import sys,json; r=json.loads(list(sys.stdin)[-1])["final"]; print(r["status"], [(x["request"]["algorithm"], x["eligible"]) for x in r["view"]["history"]])'
{"calls":[{"algorithm":"events","query":"ladder","limit":4,"gap":"动作阶段","expect":"候选地址"}]}
{"calls":[{"algorithm":"delta","query":"ladder","limit":4,"gap":"变化时点","expect":"独立的变化意见"},{"algorithm":"overview","query":"wide","limit":4,"gap":"全局上下文","expect":"分散取点"}],"parallel":true}
{"stop":"UNKNOWN","reason":"只有候选，未核验原图。"}
JSON
```

实测：`events` 提名 1453、3311、2237、697；`delta` 提名 349、1801、1830、2701；`overview` 提名 0、1191、2382、3572。三次调用、零次独立核验，最终 `UNKNOWN`。以上是预先给定的**协议测试**，不是策略、语义验证或模型成绩。指定 `python -B engine.py --aks 已锁定的选择器目录` 才会另外提供外置 AKS。例子从不接收任意视频路径、凭据或外部授权；原始查询以外的维度需要新的合法输入，不能在封存列上补造分数。

## 接入方式

```python
report = orchestrate(task, algorithms, provider, catalog=catalog(algorithms),
                     authorize=check_grant, verify=independent_read,
                     budget=Budget(max_calls=5, max_candidates=20,
                                   max_parallel=2, max_picks=4),
                     parallel_safe={"events", "delta"}, mode="external")
```

- `task` 的 `task_id/source/scope/question` 都是非空字符串。宿主先校验源、许可、范围、修订、流和精确时钟；每次独立运行使用新的任务绑定。`scope` 是宿主封装的不可扩展标识，应包含授权代次等身份。可附公开问题维度与竞争假设。不要把私有内容、答案、标签或权柄放进模型可见的数据。
- `authorize` 对 `{task_id,source,scope}` 及详细调用请求都必须明确返回布尔 `True`，缺失、异常、未知均拒绝。首次展示前，回传前后，每次执行及核验前后都检查；旧请求失效时整次停止并遮蔽报告，不自动切到其他源。宿主仍须在真正 I/O 时做连续授权和完整性校验；已送出的旧视图不能撤回。演示程序只对已钉住的公开投影做白名单检查，不是生产身份系统。
- `provider(view)` 可以是回调，也可以是 `JsonLinesProvider(reader, writer)`。视图含任务、实际能力名、目录、预算及余量、历史；算法看不到其他队列。宿主仅传入可公开的 JSON 数据。空 provider 或断开的通道为 `BLOCKED`；固定动作重放不是在线模型。每次动作只选下列一种，不记录私有推理过程。

| 动作 | 输入 | 作用 |
| --- | --- | --- |
| 定位 | `calls` 非空数组，`parallel` 默认 false | 每项指定 `algorithm/query/limit/gap/expect`，可回显同一 `scope`。一批计划一次性准入。串行批也不会偷看前项结果；有依赖时分成多轮，让提供者读完上一轮再选择。 |
| 回查 | `{"inspect":[{"call_id":"c1","id":"1453"}],"gap":"提名未验证","expect":"原图回执"}` | 只对本地有资格的指定候选回查，按预留观察席位单独收费；即使失败也扣席位。没有核验器则 `BLOCKED`。 |
| 停止 | `stop` 为 `UNKNOWN` 或 `OBSERVED`，另给 `reason` | 可附 `picks` 引用列表。后者必须给出非空 `evidence`，逐个匹配核验回执，且若有 `picks` 必须包含它们；无支持的完成请求降为未知。即使收到回执，仍可因未见另一证据而明确停止为未知。 |

每条决策保存缺口、预期、执行方式和观察状态的变化；下一轮可换算法、改问或回查。输出保留各调用及其 `(call_id,id)` 出处，引用不能只写一个帧号。按调用而非按算法作用，连同一算法的两问也不互相否决。不同提名可指向同一源帧，不能据此重复计证据。

## 独立意见、证据与状态

`algorithms[name](req)` 收到宿主绑定及 `algorithm/query/call_id/limit`，返回 `{status,candidates,...}`。每项含唯一字符串 `id` 和布尔 `selected`；视频地址须保留整数 `ordinal` 与原始整数 `pts`，由适配器在已核对的流、时基、时钟及许可中查证。零分不等于缺测，原评价保留。显式局部否决使用 `excluded:[id,...]` 加 `local_reason`，或候选内 `excluded:true`。本地资格是已选且未被自己否决。其他调用仍可独立提名同一地址。不同算法不会互读分数或收到他人的否决表。

原始答复被复制、绑定请求摘要并与 `eligible`、回执分开；回调改写副本不影响内部记录。失效、越界、格式错误、重复 ID 或异常不会给同伴发出否决。**只实现受信宿主的整项拒绝**。单地址损坏与缩窄授权必须由上游受信宿主在读取前处理，参见 [Q3 HostScope](../aks-l-qcsf3/scope.py)；若冻结投影不再合规，应拒绝整次回放，不能先取再删。任何算法都不能自行提交全局删除事实。

| 调用状态 | 含义 |
| --- | --- |
| NOT_SAMPLED | 未采到所需观察，空白仍未知。 |
| NOT_FOUND | 仅本算法本范围没有找到，不作全局否定。 |
| NOT_APPLICABLE | 输入或能力维度不匹配。 |
| FOUND_NOT_SELECTED | 有结果但未获本地席位或被自身否决，原意见保留。 |
| UNKNOWN | 现有资料不足，可同时有合格候选；算法异常另记错误类型。 |
| OBSERVED | 至少一个指定候选获得当前独立回执，只代表该观察。 |

权威状态是 `history[i].status`，不是算法自报的 `result.status`。候选自称已观察也不算。未进入最终 `picks` 的资格仍保留；未调用的算法没有意见，不写成查无结果。

`verify(req,candidate)` 是受信的**既有原图交付及独立核验**入口，回空列表表示无可用观察，或返回一条记录组成的列表。记录必须回显 `task_id/source/scope/call_id/id`、有地址时的 `ordinal/pts`，并给出非空 `reference` 指向独立回执。原型检查绑定，不重做宿主核验、不信任模型给的凭据，也不把字符串或摘要本身视为认证。回执不证明问题已解；接口不接受删除假设的动作。原图交付、语义成立、竞争解释排除需分别评价。基准中统一配额后的原图回归与这里的显式回查动作是两种接法。

## 资源与失效

- 总调用数、请求的本地配额总数、最终地址上限、累计回查尝试分别记账。后二者都取 `max_picks`，不是“每个算法都能核验 K 帧”。单次原始答复默认最多 1 MiB 规范 JSON，超限按本调用失败，不能绕过上游读写限制。预算不足不部分执行。
- 仅显式加入 `parallel_safe` 且满足并发和内存条件的独立批使用线程池，返回顺序固定为计划顺序；否则串行。可配 `costs={name: {"work":正整数,"memory":正整数字节}}` 和 `max_work/max_memory`，必须为每个在线算法提供对应估计。声明工作量按次累加，内存按并发临时占用准入；缺省工作计数为 0 表示未配置，不是零成本。它们不是操作系统限额，无法中断已在运行的回调。独立宿主仍需约束超时、子进程及模型驻留。
- `metrics` 的纳秒数区分提供者、批调度和独立核验；总量含协议复制，CPU 是当前进程，不含另起的选择器。完整进程和原图回归成本另由基准收集，不将各并发成员的墙钟相加。
- 可选 `Intermediates(binding, check, capacity)` 供受信适配器在**同一个任务**封装。精确键含任务、源、范围、许可代次、流、时钟摘要（含有理时基）、解码器、预处理、模型，再分 `clock/None` 或 `rgb|visual/(ordinal,pts)`。宿主的 `check(binding, kind, address)` 在计算前、发布和命中返回前检查修订及授权，失效后关闭整个池，任务结束调用 `close()`。同键并发只计算一次，失败不缓存；仅容纳不可变字节，按 LRU 限有效载荷，过大直接旁路。不同查询只能共享与查询无关且兼容的中间物。禁止存结果、凭证、日志或证据。不同源、改授权或版本变化新建绑定，不能重用旧池。
- [18 项机制测试](test_engine.py)含并发会合、局部冲突、追加维度、失败/撤权、错时戳、核验预算、重复键和失效。池用示例字节做机制检验；归档对照直接读取同一份固定投影，不是用它重新解码，也没有测得在线驻留收益。所有回调都是可信宿主代码；不提供不受信任代码沙箱或恶意提供者资源隔离。
