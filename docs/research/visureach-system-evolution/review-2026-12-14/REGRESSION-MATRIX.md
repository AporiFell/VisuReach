# 逐项回应及复现矩阵 · 2026-12-14

编号沿用[送审规格](../../mie-01/a0-a1/closure-2026-12-14/FSE-COORDINATION-ADDENDUM.md)。A1 在 A 组表示第一条夹具，文末 A1 指未执行的影子研究。每行实际结果均限本次独立脚本。所有真实宿主接入和签认均未完成。复跑入口及签认见[总表](FSE-REVIEW-RESPONSE.md)。脚本按下表读同名 JSON 收据，无须运行产品。

|审查发现|修正与预期|契约或脚本|测试|本次结果与原始证据|剩余阻塞|
|---|---|---|---|---|---|
|旧行兼容与历史身份混淆|合成 visual/OCR 绑定原字节、旧 ID、原图父|[A](EVIDENCE-CONTRACT-v2.md)|A1|[旧验证器往返两行相等](receipts/test_evidence.json)，4 对象、1 根、1 簇，交付 1→2|无历史授权证明|
|相同 RGB 混淆原图、附件、裁图，规范编码未定|冻结 schema、整数与最简分数，分开编码参数与 ROI|[向量](test_evidence.py)|A2|[三种 PNG 摘要](receipts/test_evidence.json)，附件 RGB 不变，角色、修订、操作参数和映射改变 ID|实现标签注册表与图像边界|
|父摘要、顺序、降版损失|有序节点 ID 加载荷摘要，无法表达即拒绝|[图检查](evidence.py)|A3|[七类拒投](receipts/test_evidence.json)，双父反序变更，孤父、环、跨源、跨修订、错摘要、错 OCR 父均拒|不支持任意新图降版|
|观察触发、统计独立、交付票混用|触发和冲突边外置，未登记同根关系保留未知|[A](test_evidence.py)|A4|[双向触发不加根，旧票拒绝](receipts/test_evidence.json)|簇清单、真实签发|
|局部与源时钟重复平移|只允许局部锚转换一次|[B](TEMPORAL-CONTRACT-v2.md)|B1|[新生成 SRT 相对与保留时间一致](receipts/test_time.json)，重复转换拒绝|真实独立源的锚|
|旧闭端和空集扩张|半开按点拆分，逐段比对六字段|[适配](temporal.py)|B2|[空集零次，两段各一次](receipts/test_time.json)，错点、错流及整体扩张均拒|完整 EW 回路|
|字幕只触边|保护窗与确证分开|[夹具](test_time.py)|B3|[无重叠，扩窗仅 possible](receipts/test_time.json)|作者同步误差|
|浮点秒和推算末端污染覆盖|原始、估计与 unknown 分列|[适配](temporal.py)|B4|[末端 8 仅估计](receipts/test_time.json)，重复、回跳、断段、缺 PTS 均拒|通用分段及漂移|
|v:0 不等于 0|枚举容器绝对流并复核帧|[夹具](test_time.py)|B5|[两音频、视频 2/3、字幕 4](receipts/test_time.json)，独立 WAV 缺锚拒绝|真实父资源映射|
|支撑不等于交付|拆分且记未查，时钟版本入身份|[B](test_time.py)|B6 + A2|[5875 未查](receipts/test_time.json)，点间动作未知|实际消费账|
|长请求中撤销不能依赖串行入口|控制与提交共用仲裁，读前复核|[C](HOST-AUTHORITY-CONTRACT.md)|C1|[屏障后拒读，第二人可写](receipts/authority.json)|真实 MCP 控制入口|
|插件 delivered 早于真实交付|计算后域撤销，拒发布与后读|[夹具](authority.py)|C2|[双人旧票和域旧代均拒](receipts/authority.json)|DSH 全部后读入口|
|授权与队列提交有空隙|撤销后出队复核，不影响他人|[夹具](authority.py)|C3|[旧槽无新字节](receipts/authority.json)，另一订阅可写|排队、分片与 stdout|
|已写字节无法撤回|提交与可读分开，重新授权仍拒旧票|[夹具](authority.py)|C4|[先行私管道字节保留](receipts/authority.json)，错通道、槽、修订拒绝|不可撤回点和外部确认|
|Q、内存、总额与旁路未定|并发最坏预留、回退再验|[D](RESOURCE-LIFECYCLE-CONTRACT.md)|D1|[超大件拒绝，两线程一胜，旁路受限](receipts/resources.json)|两宿主实际参数全缺|
|部分写与转账中断|R 兜底、转 A 后再清退|[夹具](resources.py)|D2|[注入满盘，部分文件未发布](receipts/resources.json)|真实卷满、元数据|
|租期和失主|持有拒驱逐，退出仍计费|[夹具](resources.py)|D3 + E3|[unlink 未关闭仍占一块](receipts/resources.json)|真实租钟、失主证明|
|硬链接、孤件与重复清理|活 inode 去重，未知冻结|[夹具](resources.py)|D4|[跨会话别名拒用、重复结算为零](receipts/resources.json)|共享 extent 和清理者|
|inode 再用和新会话串账|实例代次分离|[夹具](resources.py)|D5 + C4 + E4|[注入重用拒绝旧身份](receipts/resources.json)|真实会话切换、保留期|
|A0 取消不足以证明共享任务|分订阅撤销，发布与提交分开|[E](CANCELLATION-RECOVERY-PROTOCOL.md)|E1 + C3|[首人退订，另一人内部槽只记一次](receipts/recovery.json)|未测真实交付|
|末人退出后晚到|先封 task，再回收|[进程实验](recovery.py)|E2|[晚到被拒，新订阅不复活旧代](receipts/recovery.json)|整树确认与强制终止|
|单路径改名挡不住旧主|同一跨进程事务验证 policy、task、owner 和租期|[进程实验](recovery.py)|E3|[两进程一次发布，失租前后重试受控](receipts/recovery.json)|实时租钟和外部授权原子性|
|文件、索引、账和 JSONL 非一事务|权威 manifest、投影重建|[进程实验](recovery.py)|E4|[十处退出，重复恢复一致](receipts/recovery.json)，损坏或缺父隔离|断电、DB 损坏与非本地卷|
|协调者退出仍有活子进程|封权、子收割、确认后清理|[进程实验](recovery.py)|E5|[活子持有时隔离，终止后才减账](receipts/recovery.json)|多分支树、真实连续性|
|A0 归因范围|复验历史，分阶段采读写|[计量](A0-METERING-RECONCILIATION.md)|旧检查器 + meter|[直接读有内核归因](receipts/meter.json)，保留首轮偏差|设备级及真实树|
|A1 检验族、样本、功效、预算|列适用端点、六方案与有限主张|[统计](A1-REVISED-PREREGISTRATION.md)|plan + CSV|[独立复算与合成流式校验](receipts/plan.json)|无候选、独立簇、最终 n、资金|
|角色与外部批准不可推定|版本和身份分离，未知显式记录|[签认表](FSE-REVIEW-RESPONSE.md)|状态一致性|[签认 0/5](STATUS.json)|全部待有权方审查|
