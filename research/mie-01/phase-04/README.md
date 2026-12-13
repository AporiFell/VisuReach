# MIE-01 P4 · 离线获取研究小样

[固定轨迹与判据](PLAN.md) · [合成源和策略](planner.py) · [文件暂存及票据](store.py) · [四臂对照](study.py) · [生命周期](lifecycle.py) · [收据检查器](verify.py)

Python 3.12.14 标准库，Linux 本地临时目录。无需安装、提供 URL 或指定输入。脚本生成定长字节记录，模拟轨道和时间元数据，不生成可播放媒体。没有网络客户端、外部进程、账户、模型和产品调用。保留 Python 断言。

从本目录复跑，输出只写到新建的临时目录。最后一步独立核验归档收据。

```sh
set -e
results_dir=$(mktemp -d)
python3 -B study.py > "$results_dir/trace.json"
python3 -B lifecycle.py > "$results_dir/lifecycle.json"
cmp trace.json "$results_dir/trace.json"
cmp lifecycle.json "$results_dir/lifecycle.json"
python3 -B verify.py
```

[trace.json](trace.json) 保存 manifest、实际请求序列、能力与时钟状态、四组统计、分订阅票据和按请求回源结果。核对 proof_set_sha256 时剔除不同策略的票据 ID，保留请求、意图、语言、父源、字节范围、流号、载荷摘要和时轴。claims 在这里是取回记录，不是内容断言。目录和父源由夹具构造，独立检查器用整容器切片重取。脚本不解析真实容器。

[lifecycle.json](lifecycle.json) 保存 13 个独立用例。订阅竞争时不依赖胜出线程，归档排序后的票号和最终状态。其余用例单进程受控步进。超时按调度步计，重试与校验异常用状态桩驱动。文件暂存、落盘、散列比对、原子替换和清理使用本地临时文件。脚本不会操作已有媒体或生产缓存。

汇总输出的列依次为轨迹、实验臂、票据数、来源记录数、交付字节、新任务、进行中合并、已发布命中、暂存字节峰值。每个新任务保留其成品至当臂结束。统计不含常驻提供器、全量摘要核验读放大、文件系统块舍入或网络开销。
