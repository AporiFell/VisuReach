# 第七阶段合成验收复跑

[判据](../../../docs/research/visureach-system-evolution/phase-7/plan.md) · [最终输入清单](../../../docs/research/visureach-system-evolution/phase-7/frozen.json) · [报告](../../../docs/research/visureach-system-evolution/phase-7/results.md)

仅复跑本文自制素材。首次封存批已用，重放是开发回归。需要新的独立分母时另立版本、曝光记录和判据，不要改写本批。不要提交或对外发送下述临时目录的内容。

## 环境和版本

从含四个原仓的父目录执行。使用有 Git 历史的工作树，安装好 Linux 依赖并将对应解释器放在 PATH 首位。环境见报告。FFmpeg 需支持 FFV1、Matroska、PCM、SubRip 和 flite（仅既有 worker 回归）。字体 DejaVuSans-Bold.ttf，Tesseract eng。关闭 Python 优化，断言参与判分。无需模型、联网安装、全局 npm 注册、DSH 或浏览器。下列网络命令限原仓 Git 取回指定研究版本，可在对象已齐时跳过。

```sh
set -e
umask 077
out=$(mktemp -d)
export PYTHONDONTWRITEBYTECODE=1 npm_config_update_notifier=false
prepare_phase7_tree() {
    repo=$1
    dest=$2
    sha=$3
    git -C "$repo" cat-file -e "$sha^{commit}" 2>/dev/null || git -C "$repo" fetch --no-tags origin "$sha"
    git -C "$repo" worktree add --detach "$out/$dest" "$sha"
}
prepare_phase7_tree dsh-visureach dsh-visureach bc4787f9efe55d2b3160fc7fc5dc168dbe66b457
prepare_phase7_tree EvidenWeft EvidenWeft 5382726c00b4953c352e97ef44989b8cb136805a
prepare_phase7_tree PrediLoom PrediLoom d546ff0665a499ac289968a3404789f59278c46b
prepare_phase7_tree EvidenWeft-Archive EvidenWeft-Archive d1557b145b6733a948fcd5f4703be2dd156f8973
prepare_phase7_tree dsh-visureach rc 9b3a8d97fe67678a9011972bb0f298f8e5470bbf
prepare_phase7_tree EvidenWeft ew 323df669bb806984e18c25b3a75756504d646491
prepare_phase7_tree PrediLoom pl 9e212088c930bce2e02d24ef74dbc337ab0a0726
q=research/visureach-system-evolution
r="$out/dsh-visureach/$q/phase-7"
d="$out/dsh-visureach/docs/$q/phase-7"
cost="$out/EvidenWeft-Archive/docs/$q/phase-7/check_costs.py"
```

## 顺序执行

```sh
python -B "$r/freeze.py" "$out/sources" vr7-20261214
cmp "$out/sources/lock.json" "$d/frozen.json"
python -B "$r/collect.py" "$out/run" "$out/sources" "$out/rc" "$out/ew" "$out/pl"
python -B "$r/judge.py" "$out/run" "$out/sources" > "$out/local-score.json"
python -B "$cost" "$out/local-score.json" > "$out/local-cost.json" || test "$?" = 2
```

- [制片](freeze.py)校验码流和像素。生成器内含规则，制片和评分信任本机制作者。执行端不读取 key 文件、不加载 EW 判定或 PL 建议。授权根只包含本批自制媒体或当前测试副本。正式采集和判分分进程，访问隔离靠测试分工，同一身份可访问本地评测目录。若输入锁不同先记录环境差异。另用不同种子及 `collect.py` 末尾的 `--dev` 仅作排练，开发批缺少正式轮数，不进入正式判分。
- [采集](collect.py)需新的空位置。沿用旧研究脚本的 Git 导出、离线打包安装、stdio 客户端、已知程序计数与 wait4，不执行旧用例。两包任一清单不同即停止，实际身份可查 run.json。每次有进度标识。失败在 rows.jsonl 留格。不要同时跑其它计量。[宿主](host.mjs)通过安装后的 index.js 进行正常取消和自有会话续读。它仅为本地测试使用。
- [判分](judge.py)读取已结束的采集、独立源解码和本地键，必须有同级 EW、PL 的测试提交。它使用保留的缓存原图和目录，不能只传 JSONL。核对引用时保留当次 ID，跨会话只比对应关系和稳定内容。调用序列固定，附加评分不能反馈到执行。检查未通过时输出失败类别并非零退出。不得删掉慢轮。
- [Archive 复算器](https://github.com/AporiFell/EvidenWeft-Archive/blob/d1557b145b6733a948fcd5f4703be2dd156f8973/docs/research/visureach-system-evolution/phase-7/check_costs.py)只读本地判分摘要，重新核对版本、完整分母、顺序和六格预算。退出 0 表示此次样本在预算内，2 表示 HOLD，其他错误需查输入或执行。请检查 local-cost.json 中各格 failed 列表。耗时因机器而异，另一次通过不会取消本批失败。
- 复核完成后用原仓的 `git worktree remove` 回收此次新建的干净临时检出。其余媒体、缓存、包、账本和原始输出只在获准临时位置保留，按本地留存要求处理。

## 附加开发回归

```sh
node --check "$r/host.mjs"
python -B "$r/../phase-6/test_worker.py" -v
for repo in PrediLoom EvidenWeft; do
    (cd "$out/$repo" && python -B -m unittest discover -s tests &&
        python -B -m unittest discover -s "$q/phase-4" &&
        python -B -m unittest discover -s "$q/phase-7")
done
python -B "$out/EvidenWeft/$q/phase-3/test_neighborhood.py" -v
```

旧阶段若要求不同插件树，请按各自文档固定历史检出。上述命令不启动 B0、BM02 正式观察、BM03/AKS、媒体下载或付费调用。
