# QCSF-6 / 1：操作员与 Agent 接口

运行入口是 [checkpoint.py](checkpoint.py)。从本目录、受信任的离线工作树运行，锁定条件见[环境](environment.lock.json)、[资源基线](PERFORMANCE.md)。保留 Git 对象：原版 0.6 插件树必须干净；使用字幕或批量回查时另需本仓库的 `9b3a8d97fe67678a9011972bb0f298f8e5470bbf` 对象。EW 与 PL 是两个独立、干净、锁定的源码检出，不用可漂移的 main。不要使用 `python -O`。务必使同一 Python 解释器在**清空 PYTHONPATH 后**仍能加载原插件所需的 OpenCV、Pillow、NumPy；rc.5 子进程清理了该变量。无需网络或 API 密钥。

## 一次会话

`Checkpoint` 每次只接受受信宿主给出的**一份**完整本地视频授权（给定目录下普通不可变单视频流，视频流序号 0，固定尺寸，无旋转，严格递增整数 PTS）。`task_id`、`scope` 是可公开的标识与授权代次，不得是凭证。摘要必须来自事先核准的文件；不要接受模型提供的路径、摘要或回调。限制授权的租户/部分视频不在本演示的支持范围内。可传 `authorize(req)->bool` 持续复核，拒绝后不可复用实例。默认检查不是生产授权服务。私有报告、原件、原始文件、路径与版本内票据不能直接转发给模型。

示例使用**新生成**的 12 帧夹具，只有这时示例程序本身也是素材的授权方：

```sh
python -B - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from checkpoint import Checkpoint, Limits, trace, source_digest
from integrated import fixture
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    video=fixture(root)
    grant=dict(task_id="control",source=source_digest(video),scope="generated:stream0:whole:v1")
    ref=dict(call_id="c1",id="0")
    actions=[
        dict(calls=[dict(algorithm="navigation",query='{"mode":"catalog"}',limit=3,
                         gap="Need endpoint",expect="Exact source addresses")]),
        dict(inspect=[ref],gap="Need pixels",expect="Independently verified source"),
        dict(calls=[dict(algorithm="delta",query='{"grid":8}',limit=4,
                         gap="Need more candidates",expect="Adjacent RGB changes")]),
        dict(disclose=dict(images=[ref])),
        dict(stop="UNKNOWN",reason="One original does not establish the event")]
    with Checkpoint(video,grant,allowed_root=root,enable=["navigation","delta"]) as cp:
        report=cp.run("Where should we inspect?",trace(actions),mode="fixed-control",
                      limits=Limits(context_images=1,context_bytes=1<<20))
    print(report["status"], report["budgets"], cp.stats()["mcp"])
PY
```

会话只有一次 `run`，其内允许多轮。调用方可传任意**受信**决策回调 `provider(view)->action`，或令外部提供者逐行读写：

```sh
python -B checkpoint.py --media "$VIDEO" --root "$GRANTED_DIR" --sha "$TRUSTED_SHA256" \
  --task sample --scope whole-stream0-v1 --question 'Which address merits inspection?' \
  --enable navigation,delta --context-images 1 --context-bytes 1048576
```

每接收一行视图后写一条 JSON 动作，不输入任意原生工具名。动作同 [Q4](../aks-l-qcsf4/INTERFACE.md) / [Q5](../aks-l-qcsf5/HOST.md)：`calls` 中的 `query` 是 **JSON 字符串**，可以附 `parallel:true`；`inspect` 指引用，`disclose` 显式取详情或已核验图片；最后 `stop`。终止消息只有 ABI、closed 和 status。用 `disclose.details=["c1"]` 读取测量和下一页游标，不能把近期摘要中的省略理解为删除。例：

```json
{"calls":[{"algorithm":"navigation","query":"{\"mode\":\"catalog\"}","limit":4,"gap":"where","expect":"addresses"}]}
```

- `enable` 是明确白名单，不预先执行全部能力；`observer=False` 禁用原图核验与披露，但已启用的导航依旧可以打开真实 0.6 宿主。替换已启用的发现算法用 `replacements={name:(callable, cost, public_description)}`，三者均由宿主提供；不能替换证据核验或赋予全局删除权。
- `parallel_safe` 为宿主声明的启用子集，仅接受未替换的 Q5 算法、navigation 和 grid。默认串行；MCP 和同一适配器组各有锁，提交并行不保证硬件并行。完整 EW 调用另有模块级锁保护临时插桩。不同源码版本不要在同一解释器混装。
- `Limits` 分三账：发现按调用、席位、声明采样点及帧问对；观察按回查尝试；上下文按累计 JSON 字节及图片。全帧/窗口未提供可信点数或特征上界，有限 `samples` 或 `features` 时拒绝，不退化为稀疏采样；导航按页预留不含冷索引。每个算法返回受 Q4 的 1 MiB 上限约束；超限为该次失败，不缩小测量范围或静默截断。支持页的算法可减小 limit 后重试。
- `report["view"]["history"]` 是逐调用独立私账；`addresses` 仅关联同址，`disclosures` 是披露摘要。`UNKNOWN` 允许伴随真实原件。provider 为空时 `BLOCKED`，不改用归档。后续回合可换算法、追加范围、保留竞争候选；未命中不证明不存在。
- `cp.artifact(call_id,name)` 仅在有效授权生命周期内读取该调用的原始私有字节：full 的 receipt/catalog/wave JSON、fine 的 catalog JSON、dacf 的 scan/gap JSON、relations 的 routes/relations-receipt JSON 或 measurements.json.gz。时间投影的底层文件是全帧目录，输出边界以 coverage 为准。退出删除临时区。退出后取 `cp.stats()` 才包含完整 rc.5 生命周期统计。

## 能力参数

|算法|query 例 / 选项|
|---|---|
|overview / navigation|`{}`；navigation 的 mode 可为 catalog（order=earliest/latest/overview）、wave、change、evidence、graph（需要源 frame_id）、triggers。页长由 limit 控制，1–30。|
|full / dacf / relations|`{"cursor":0,"dimension":"D2"}` 仅筛选 full **输出页**；dacf 用 `{}`；relations 用 `{"channel":"E","cursor":0}`（R0/R1/R3/R4/spatial/E）。|
|amr / fine|`{"bounds_pts":[0,1000],"roi":[0,0,90,60]}`。闭区间，ROI 为源像素 xywh；fine 必须有 bounds_pts，省略 ROI 是时间投影。|
|grid|`{"method":"incremental","levels":[4,8]}`。equal/nested/incremental/focused；focused 可传半开 focus 窗口。最高层不超过 limit 和 256；只出计划。下一次显式把 ordinal 列表作为 points，不隐式更改调用方网格。|
|delta / ew|`{"grid":8}` 或 `{"points":[0,3,6,9]}`。points 是有序无重复源序号，不是秒。|
|qcsf / events / aks|`{"texts":["a chair","a desk"],"grid":8}`，limit 至少为问题数；显式 points 可替换 grid。需本地锁定 weights；aks 另需 aks_root。|
|retrieve / prediloom|`{"questions":[{"terms":["local_point_pairs"],"operator":"any","answer":"yes"}],"excluded":[]}` 或 `{"goals":["change","distance","scope"]}`。静态可行性与计划建议独立。|
|subtitle|`{"start":0,"end":3,"query":"moon","cursor":0,"page_size":2,"channel":"subtitle"}`，秒；不接受 auto/ASR。|

额外依赖由宿主传 `ew_root`、`pl_root`、`weights`、`aks_root`（CLI 相应为 --ew/--pl/--weights/--aks）。无需的路径不要传。`capacity` 和 `feature_bytes` 是任务内 RGB 和特征缓存字节上限，非整进程上限。默认 `aligned=True`；`reuse=False` 禁用适配器复用，不重启全部宿主或清除系统缓存。

## 两条显式操作员路径

同一入口的每个实例只可选 `run`、`native`、`batch` 三者之一。后两者是受信宿主命令，不是向外部 Agent 新增任意 MCP 透传。均不产生模型上下文，结果可能含本地路径、临时引用和二进制 PNG，只交付给原调用宿主。不能把调用方式改换当作绕过授权及预算的办法。

1. `enable=["navigation"]`、observer 打开。用 `cp.native([{"kind":"triggers"},{"kind":"recheck","trigger_step":0,"item":0,"start":0,"end":1,"fps":5,"page_size":2},{"kind":"resample","start":0,"end":1,"count":2}])`。触发器在本会话内解析，序号从 0 开始。另有 routes、figure(pts)、appearance(pts)、compare(pts_a,pts_b)、semantic(query)。在打开前保守预留，figure/appearance 各 1，compare 2，recheck 按页、resample 按 count，独立核验重解不是新增证据。完整实测序列见[测试](test_checkpoint.py)。
2. 仅 rc.5，传 ew_root 和 pl_root，observer 打开，按需 `enable=["subtitle"]` 或不启用任何发现算法。用 `cp.batch([(1,200),(3,600)],time_base="1/1000",queries=[...])`，每项为 (ordinal,pts)，必须与该源真实时钟完全一致，1–8 个升序原图，可无字幕。前置及逐工具复核所有请求，任一地址被拒绝则整组停止。此处是单宿主联合批处理，**不是**跨 0.6 与 rc.5 合并原图或票据；普通 agent inspect 仍逐笔核权。

另有非视频辅助函数 `kernel(rows,queries,binary=...,binary_sha256=...)`，协议见[原试验](../aks-l-rust/rust/README.md)。默认 Python，显式固定可执行文件摘要时执行 Rust 并与 Python 对照，不把外部任意二进制交给模型。

## 回归

```sh
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export Q5_EW="$EW" Q5_PL="$PL" Q5_WEIGHTS="$WEIGHTS" Q5_AKS="$AKS" Q5_RUST="$PILOT"
python -B -m unittest -v test_checkpoint
```

缺外部包或二进制时个别用例跳过，不能记为已通过。不要把包含压缩帧的中间结果、静态能力描述或测试中的局部拒绝控制当作实时模型输出。
