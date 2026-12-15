"""Normal rc.5 HTTP path, bound to loopback. No site credentials or external media."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread

from compare import paths
from fixtures import ZERO, check, digest, execute, generate
from mcp import server


def check_download(root, rc5, ew, plugin):
    clip = generate(root / "fixture", ZERO)
    data = clip.path.read_bytes()
    media = root / "media"
    media.mkdir()
    jar = root / "empty.txt"
    header = b"# Netscape HTTP Cookie File\n"
    jar.write_bytes(header)
    visits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/fixture.mkv":
                self.send_error(404)
                return
            visits.append(True)
            self.send_response(200)
            self.send_header("Content-Type", "video/x-matroska")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{http.server_port}/fixture.mkv"
            with server(root / "default", media, rc5=rc5, evidenweftPath=str(ew)) as client:
                result = client.rpc("tools/call", name="video_open", arguments=dict(path=url))
                check(result.get("isError") and "allowDownloads" in result["content"][0]["text"]
                      and not visits, "expected default refusal before download")
            with server(root / "enabled", media, rc5=rc5, evidenweftPath=str(ew),
                        allowDownloads=True, downloadDir=str(media), cookiesFile=str(jar)) as client:
                opened = client.call("video_open", path=url, use_cookies=True)[0]["text"]
                first = opened.splitlines()[0]
                check(visits and first.startswith("Downloaded: "), "MCP download receipt")
                path = Path(first.removeprefix("Downloaded: "))
                check(path.parent.parent == media and digest(path.read_bytes()) == clip.source
                      and not (path.parent / "session.txt").exists()
                      and jar.read_bytes() == header, "local copy, cleanup or download digest")
                track = client.value("video_text_search", channel="subtitle", query="menu")
                check(track["source_sha256"] == clip.source and track["total"] == 1, "download binding")
        finally:
            http.shutdown()
            thread.join()
    execute("node", Path(__file__).with_name("download_options.mjs"), plugin, clip.path, jar, media)
    print("rc.5 MCP loopback, default refusal, yt-dlp, path, empty jar cleanup and option checks passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check_download(Path(temp), *paths())
