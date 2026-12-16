# Long-Video Execution & Verification · 可选复现包

先打开单独交付的中文 Markdown 报告。不需解压才能阅读结论。
ZIP 仅包含隔离研究分支的代码、配对原始计数、结果与补丁，不含视频、原图、题文、
权重或凭据。要复跑真实素材，请合法取得 URO-03 已冻结的 Video-MME v1 样本；
使用已有合法副本，校对固定 SHA，不需要重下大片归档。

精确父提交 `58498f7b24a74d7e12626f4229573b99a6ffd5dd`（URO-03 PARTIAL，
QCSF-6 仍 PARTIAL）。若你的检出只有公开 QCSF-6，先导入此前 URO-03 ZIP 里的增量包。把本轮 Git 增量包作为来源，不对公开 main 做任何操作：

```sh
git bundle verify /absolute/path/Long-Video.bundle
git fetch /absolute/path/Long-Video.bundle \
  refs/heads/research/visureach-long-video:refs/heads/research/visureach-long-video-review
git switch research/visureach-long-video-review
python -B research/visureach-system-evolution/long-video/verify.py --committed
```

也可在从该精确父提交新建的分支用 `git apply --check`、`git apply` 检查和应用
`Long-Video.patch`，然后不带 `--committed` 运行验证。复现说明在各实验子目录。
本包不是产品发布或安装包。
