# URO-08 · Dependency Execution & Acceleration

研究入口，默认关闭。见 [RESULTS.md](RESULTS.md)。本目录只处理完整请求。按需关系另有独立研究分支。

## 运行环境

在本目录运行。使用 Linux、procfs、cgroup v2、taskset、Git、带 filter 文件支持的 FFmpeg / ffprobe、Node，以及干净的指定 EW checkout。需要 CPU 0、1、2 可用。P 必须在仓库外的私有空磁盘目录，禁止将原始日志、证据或视频放入 Git。先核对主机进程、负载、CPU 配额、内存余量和文件系统。禁止其他实验并行，共用同一个私有 TMPDIR。保留系统页缓存。

```bash
set -eu
umask 077
export P=/absolute/private/empty-directory
export Q5_EW=/absolute/path/to/EvidenWeft
mkdir -p "$P/tmp"
export TMPDIR="$P/tmp"
python3.12 -m venv "$P/env"
source "$P/env/bin/activate"
python -m pip install numpy==2.3.5 opencv-python-headless==5.1.0.95 scipy==1.17.0 pillow==13.0.0 psutil==7.2.2
source env.sh
test "$(git -C "$Q5_EW" rev-parse HEAD)" = 323df669bb806984e18c25b3a75756504d646491
git merge-base --is-ancestor 53f754f691e735539892298868434145252441d1 HEAD
git diff --exit-code 53f754f691e735539892298868434145252441d1 -- ../uro-05 ../uro-06 ../uro-07 ../../../video_observer_offline060
python -B ../uro-07/review.py
python -B verify8.py
```

## 授权素材与执行顺序

仅接受 [URO-03 归档目录](../uro-03/academic/videomme_sample.json) 和 [历史哈希](../uro-03/academic/videomme_media_hashes.json) 同时匹配的原片。上游 lmms-eval/Video-MME 固定 ead1408f75b618502df9a1d8e0950166bf0a2a0b。若按官方 ZIP 成员恢复，只取目标本地头、文件名、扩展和压缩体，检查每次 HTTP 206、Content-Range 起止及归档总长度、实际长度、头部成员名和解压后长度、CRC32、SHA-256。此目录没有下载器。将已获授权的成员按原文件名保存在 P 根目录，先只准备 4ZK-m01XSQ8.mp4。preflight 先验文件和身份再探测，输出 MATCHED 才能读准入建议。缺失或错配退出 3。对任何旧入口也要读取 status。

```bash
taskset -c 1,2 python -B preflight.py "$P" 298
python -B series8.py "$P" 298 baseline
python -B series8.py "$P" 298 diagnosis
for stage in d1 spatial prefix; do
  taskset -c 1,2 python -B probe8.py "$P" 298 "$stage" > "$P/298-$stage.json"
done
for plan in packet windows bundle; do
  python -B series8.py "$P" 298 "$plan"
done
```

每次计划使用新的 case-plan 目录，rows.jsonl 按实际顺序追加。四次 baseline 必须都 complete 且 matches 为真。所有 298 运行核对冻结 U5 回执和原始时钟 SHA。diagnosis 启用嵌套计时与最多 288 个根的顺序摘要。packet 仅改变双窗口完成对象，windows 只改变 compact 槽数，bundle 比较 A 与双窗口 compact + thin + LK。取保守槽数，禁用三槽。准入建议来自 U7，不改变实际默认分派。只有在评估内存和输出空间后才显式运行实验。没有匹配的完整短片回执就停止自然序列。

```bash
taskset -c 1,2 python -B preflight.py "$P" 381
taskset -c 1,2 python -B probe8.py "$P" 381 prefix > "$P/381-prefix.json"
python -B series8.py "$P" 381 medium
# Only if the conditions below hold and after reviewing the previous two rows
python -B series8.py "$P" 381 extended
# Separate stage only
taskset -c 1,2 python -B preflight.py "$P" 644
taskset -c 1,2 python -B probe8.py "$P" 644 drain > "$P/644-drain.json"
```

381 要求 GWNzRtKzIRA.mp4，644 要求 EVBCLAaflaw.mp4。medium 用相同 C 路径作单槽和双槽组合比较，先核对 27,881 根中前 288 根四份有序指纹。510 s 同守卫。仅在两次均因墙钟停止、候选进入关系阶段且已完成至少 5,000 根、采样 RSS 至多 2,400 MiB、磁盘空余至少 12 GiB、cgroup 余量至少 4 GiB 时，才考虑单列一次 1,800 s 完整性探索。无独立完整参考的首次成功只能建立自参照，不能证明跨臂等价或速度。644 只消耗全帧 BGR 流并核对时钟长度。

## 复现机制控制

沿用 U4 回归输入。不能替代自然验收。保持文件名 control.mkv 以复用 U7 原生回执。首条 smoke 单独预热，不计为配对。遇到失败保留目录并停止，完成诊断后将整个目录另存，重跑整个计划。失败和主机波动不会确定性复现。

```bash
python -B -c 'import os; from bursts import Path,render; render(Path(os.environ["P"])/"control.mkv",180)'
PACKET8=1 U7='two spatial reuse' URO6_D1=joint taskset -c 0 python -B run8.py "$P/control.mkv" "$P/smoke.json" --cpu 1,2 --mode A --seconds 120
for plan in packet windows bundle baseline diagnosis; do
  python -B series8.py "$P" control "$plan"
done
for stage in spatial d1 prefix faults; do
  taskset -c 1,2 python -B probe8.py "$P" control "$stage" > "$P/$stage.json"
done
for t in test_u8.py ../uro-07/test_u7.py ../uro-05/agent/test_lifecycle.py ../uro-06/a/test_a.py; do
  U7_CONTROL="$P/control.mkv" taskset -c 1,2 python -B "$t" -v
done
```

[run8.py](run8.py) 从主管进程到实际子进程保留同一入口。仅 PACKET8=1 与 one/two 设置一起启用 [packet8.py](packet8.py)。冻结 joint 使用 URO6_D1=off，A 使用 joint。每次工作前绑定 EW 和宿主 runtime 并检查原始 D1 源码。离线 [verify8.py](verify8.py) 断言本次已发布的成功、失败和阻塞记录，不能代替现场独立核验。
