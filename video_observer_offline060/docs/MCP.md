# Standalone MCP server

[Setup](SETUP.md) · [Media](MEDIA.md) · [中文](MCP_zh.md) · [Node.js](https://nodejs.org/)

VisuReach connects to MCP clients over standard input and output (stdio). DSH users can run the plugin directly without a separate server.

## Server arguments

Use Node.js 24. Set the command to `node` and pass the following arguments in order. Keep each path as a single argument, including paths with spaces.

| Position | Argument | Purpose |
| --- | --- | --- |
| 1 | Absolute path to `mcp_stdio.js` | Entry point in the plugin directory, named `package` in an extracted archive |
| 2 | Absolute path to a JSON configuration file | Runtime, engine and cache settings |
| 3 and later | Absolute paths to video directories | At least one existing authorized directory. Additional directories are allowed |

## Configuration and access

The configuration file accepts plugin settings including `pythonPath`, `ffmpegPath` and `cacheDir`. Integrated 0.7 builds require EvidenWeft in the selected Python environment or at `evidenweftPath`. Set `"ic01": false` to use the bundled engine.

The server checks resolved paths, including symlink targets. The connected client should list `video_open`. The model must accept images to inspect frames.

## Network downloads

URL-capable versions allow local files only by default. Enable `allowDownloads` only for trusted clients. Set `downloadDir` to an existing authorized directory or one of its subdirectories. The server machine manages download tools and credentials.
