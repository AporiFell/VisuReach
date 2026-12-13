# RTA-01 离线取证

本目录是独立的历史数据读取器。它从 DSH v4 会话解压所有连续 Zstandard 帧，将宿主事件与两版收据逐行关联，再分离私有逐步记录和公开投影。不加载观察插件、算法或网络客户端。仅接受已核对散列的 ECR-03 B 原件。不要把私有目录放入版本库或同步盘。

Python 3.14，在本目录运行以下命令。第一项输入是私有 ECR-03 根目录，第二项是 Archive 在 4cac42644234dfbd050aa222633fe31e37194999 的 bm02/research/ecr-03。预先限制私有父目录权限，两个输出使用新目录。

    py -3.14 -B test_audit.py
    py -3.14 -B audit.py PRIVATE_ECR03 ARCHIVED_ECR03 PRIVATE_STEPS PUBLIC_TABLES

按 step-NN.json 查 blocks、deltas（按块索引存储宿主毫秒与原增量）、history_message_seqs、tool_results 和 timing。原会话按 seq 取工具返回及上下文，勿把历史索引当作逐字 HTTP 请求。公开仅有三张表。异常时保留部分文件，须在新目录重试，退出非零的结果不得发布。凭据模式检查只是附加保护，导出仍需人工复核。

验证覆盖时差、损坏增量、凭据拒绝、禁止覆盖。历史回放检查会话与收据哈希、路由、消息对应、工具参数、终态、签名存在性、用量、输出及计时。25 步两次导出逐字节一致。观察插件及其算法绑定没有变化。
