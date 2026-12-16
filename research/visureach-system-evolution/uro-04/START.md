# URO-04 · 复核和复现入口

首选 GitHub 的独立研究分支 research/visureach-uro-04，报告在本目录 README.md。代码、报告、配置及小型计量记录均可公开复查；不含原片、模型、原图或大型临时回执。可选 ZIP 是同一研究目录及补丁、增量包，不是安装包。

与旧 Long-Video ZIP 不同，URO-04 的本地研究提交与公开分支同时基于**已公开的** 8f3dd855932ae80f082a38c074407b69b2e475d7。它和旧本地 02390bc38c3784ac6b651afb1e52e5b01d338f58 的树相同，但提交身份不同。应以公开父提交为起点，避免误用旧 ZIP 专用的严格父链检查。GitHub 调整提交元数据时，本地与公开 URO-04 头提交号可不同，文件及父提交仍一致。

```sh
git fetch https://github.com/AporiFell/VisuReach.git refs/heads/research/visureach-uro-04
git switch --detach FETCH_HEAD
python -B research/visureach-system-evolution/uro-04/verify.py --committed
```

若从 ZIP 复现，可在公开父提交中验证并导入 URO-04.bundle（不需要改变 main），或对同一父提交 git apply --check URO-04.patch。检出对应的提交后再使用 --committed；仅应用未提交补丁时使用不带该参数的内容验证。完整运行依赖及有界实验在各子目录的 README。
