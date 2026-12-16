# 可信宿主内的独立批量原图核验

这里复用上一阶段 long-video 的原生证明器。任务只可使用已绑定、预声明的精确源
地址，保留 Q6 取得的完整时钟及索引语义。先保留有限原图和字节额度，再一次下发
原生独立 claim_verify。分组 seek 使用真实 PTS、时基、帧尺寸和独立 PNG 哈希；
不匹配回到严格的独立顺序源解码。交付与核验的临时数据不互为证明，也不将
stock 路径的派生状态当作新的原图。该辅助入口不向模型开放，不是默认运行时。

三个 51 帧机制套件均为同一生成源、每套 ABBA。分别为流式 DACF + grouped、
分页 + 流式 DACF + grouped、分页 + 流式 DACF + forward。每套 4 个相同授权/
帧支持的完整请求。所有曝光调用、9 份原生完整产物及 4 张原图的源、序号、
PTS、时基、核验/附件摘要跨臂一致；组内的每个发布回执都经独立原文件 RGB 复核。
同一源反复出现，槽位计数不应当成独立视频样本。grouped 在此控制为 3 次独立源
解码，forward 1 次，stock 4 次。保守工程默认仍未变。

```sh
export Q5_EW=/absolute/path/to/EvidenWeft
disk=/absolute/path/to/private/block-filesystem
export TMPDIR="$disk"
python -B integrated.py --suite --page --mode grouped --disk "$disk" --out grouped.json
python -B integrated.py --suite --page --mode forward --disk "$disk" --out forward.json
```

旧 grouped 记录由同一 overlay TMPDIR 承载，未填写后加的显式 spill_type 字段；
forward 回归同时验证了显式非内存盘选项。即使选择 8 个像素槽，生成控制的完整输出
也可能使用额外 Python 容器和原生临时缓冲。没有把这个阶段的小幅墙钟差和上轮
50 分钟真片的证明器收益相加，也没有把本次生成用例说成真实一小时整链。


`clock_expiry.py` 用新鲜和虚拟老化 300 秒的租约做机制对照（不修改默认 TTL 或真实源 PTS）。
新鲜时导入原时钟，超过 TTL 时记录一次失效并从原始媒体重新枚举；两臂每张原图均通过
原生独立验证和外部 FFmpeg RGB 对照。后续生产逻辑不能把缓存未命中或已失效当作
观察失败，更不能延长跨授权访问补救。真实自然片的实际超时/重试单独记录。
