# 全帧流式 DACF 与关系像素容量

源码与 SHA 锁定于实验清单和 Q6 父树。用已授权原媒体文件；实验结果的外置存储目录
必须在非 RAM 卷。60 分钟关系存储控制需要约 20.74 GB 可写磁盘，建议预留至少
23 GB。不要把生成媒体或原始输入写进研究仓库。所有结果语义是测量或核验状态，
不是语义推断。下列命令的 feed 不是抽帧。

```sh
export Q5_EW=/absolute/path/to/clean/EvidenWeft
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
disk=/absolute/path/to/private/authorized/overlay-or-block-volume
python -B guards.py -v
python -B scale.py --disk "$disk" --video "$MEDIA/UZvydHZKyww.mp4" --pair --out parity.json
python -B scale.py --disk "$disk" --minutes 5 15 30 50 60 --out scale.json
python -B scale.py --disk "$disk" --video "$MEDIA/EVBCLAaflaw.mp4" --out real-dacf.json
python -B spool_capacity.py --disk "$disk" --minutes 60 --out capacity.json
```

要对比用真实 644 的前轮全量原 DACF 边摘要，参见父提交
`long-video/full/real.jsonl` 的两次 stock DACF。新路径保留逐边 JSONL 摘要和兼容
前轮的 canonical-JSON 连串摘要。有匹配的前轮完整边，不等于本轮完整目录/关系重算通过。

- `scale.py` 将完整 FFprobe 源时钟与 FFmpeg 同一输入流的 `showinfo` PTS 逐帧
  配对，并保留实际 decoded count、像素 recipe 和授权身份。两个解码/探测进程
  都计入树内存；脚本直接应用 Q6 时遵守其已经验证的时钟和原生顺序，不把额外
  时钟诊断泄漏回推成证据。没有 PTS 就停，不猜；错误前不公布完成。
- `checkpoint_dacf.py` 只替换可信 Q6 串行宿主的 DACF，保持原来 D1–D6/关系/
  ROI 入口，保留 stock DACF gap planner。回执逐条写，后续原版 gap 分析仍会为
  全量时钟和边构造索引、坐标等元数据，未证明整个间隙计划恒定空间。
- `spool_capacity.py` 构造真实连续 25fps 编码源，读写关系实际用的 `Pages`；
  所有源帧写入 BGR+灰度，随后点读检验乱序寻址、校验位和缓存上限。点读
  是存储压力控制，不宣称用点读替代算法必要的完整观察。逻辑写入、分配块、
  物理存储读写及逻辑管道字节分开。测试盘自动关闭与清理，不留下媒体。
- 壁钟包括源固定与启动边界，CPU 是回收子进程或指定工作阶段（见 JSON 字段）；
  RSS 是采样整树峰值，可重复计共享页和遗漏短峰；不是系统页缓存或持久硬门槛。
  有界的声明仅用于可盘点像素工作集及页面缓存。完整磁盘输出与原模型状态都计量，
  不包装成固定占用。复现机器若无足够空间应显式失败，不缩短或删帧。
