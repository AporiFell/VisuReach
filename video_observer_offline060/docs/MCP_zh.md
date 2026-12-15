# 独立 MCP 服务

[安装与排错](SETUP_zh.md) · [视频下载与语音](MEDIA_zh.md) · [English](MCP.md) · [Node.js](https://nodejs.org/)

VisuReach 可以通过标准输入输出（stdio）连接 MCP 客户端。已在 DSH 中启用插件的用户无需再启动独立服务。

## 服务参数

使用 Node.js 24。客户端的启动命令为 `node`，下列参数按顺序独立传入。路径包含空格时也应保持为一个参数。

| 顺序 | 参数 | 含义 |
| --- | --- | --- |
| 1 | `mcp_stdio.js` 的绝对路径 | 入口位于插件目录，解压包中为 `package` 目录 |
| 2 | JSON 配置文件的绝对路径 | 指定运行环境、引擎与缓存位置 |
| 3 及以后 | 视频目录的绝对路径 | 至少一个已经存在的目录，可追加多个目录 |

## 配置与权限

配置文件使用 `pythonPath`、`ffmpegPath` 和 `cacheDir` 等插件设置。0.7 集成版还需让 Python 能加载 EvidenWeft，可通过 `evidenweftPath` 指定。设 `"ic01": false` 可使用内置引擎。

服务检查文件的实际路径，符号链接的目标也必须在授权范围内。连接成功后，客户端的工具列表应包含 `video_open`。模型需要支持图片输入才能分析画面。

## 网络下载

支持下载的版本默认仅开放本地文件。只有在客户端可信时才启用 `allowDownloads`。`downloadDir` 必须指向已存在的授权目录或其中的子目录。下载工具和登录凭据由服务所在的电脑管理。
