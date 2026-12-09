"""可选的回环只读入口：只提供生成物和白名单源码，不托管仓库目录。"""

import hashlib
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from backend.core.config import ROOT

from .render import digest


def allowed_sources(snapshot):
    paths = {item["path"] for item in snapshot["files"]}
    paths.update(f"backend/migrations/versions/{r['id']}.py" for r in snapshot["migrations"])
    paths.update(f"backend/modules/{m['code']}/README.md" for m in snapshot["modules"])
    paths.update(
        {"backend/core/schema.py", "docs/mysql/current-data-dictionary.md", "docs/architecture/README.md"}
    )

    def permitted(name):
        path = ROOT / name
        code = name.startswith("backend/modules/") and name.endswith((".py", "/README.md"))
        code = code or (name.startswith("frontend/src/") and name.endswith((".ts", ".tsx", ".css")))
        code = code or name.startswith("backend/migrations/versions/") and name.endswith(".py")
        fixed = name in {
            "backend/app.py",
            "backend/core/schema.py",
            "backend/core/unit_labels.py",
            "docs/mysql/current-data-dictionary.md",
            "docs/architecture/README.md",
        }
        return (
            (code or fixed)
            and path.is_file()
            and path.resolve() == ROOT.resolve() / name
            and not path.is_symlink()
        )

    return {name: ROOT / name for name in paths if permitted(name)}


def source_page(path, expected=None):
    raw = path.read_bytes()
    changed = expected is not None and hashlib.sha256(raw).hexdigest() != expected
    css = "body{font:14px system-ui;margin:24px;color:#172033}li{white-space:pre;font:13px monospace;line-height:1.7;padding-left:12px}li:target{background:#fff1bd}a{color:#3156d9}p{max-width:85ch}ol{padding-left:5em}"
    rows = "".join(
        f'<li id="L{index}"><code>{html.escape(line)}</code></li>'
        for index, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1)
    )
    status = (
        "注意：源码在地图生成后已经变化，请重新生成地图再核对行号。"
        if changed
        else "当前工作区源码，只读展示；不代表正式环境代码。"
    )
    policy = f"default-src 'none'; style-src '{digest(css)}'; base-uri 'none'; form-action 'none'"
    return f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{policy}"><title>{html.escape(path.name)} · 源码审查</title><style>{css}</style><h1>{html.escape(path.name)}</h1><p>{status}</p><p><a href="/">返回审查地图</a></p><ol>{rows}</ol></html>'.encode(
        "utf8"
    )


def handler_for(output, snapshot, port):
    sources = allowed_sources(snapshot)
    hashes = {item["path"]: item["sha256"] for item in snapshot["files"]}
    index = (output / "index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.respond(head=True)

        def do_GET(self):
            self.respond()

        def respond(self, head=False):
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                self.send_error(403, "Loopback host required")
                return
            url = urlsplit(self.path)
            status, kind = 200, "text/html; charset=utf-8"
            if url.path in {"/", "/index.html"}:
                body = index
            elif url.path == "/review-map.json":
                body = json.dumps(snapshot, ensure_ascii=False).encode("utf8")
                kind = "application/json; charset=utf-8"
            elif url.path == "/source":
                name = parse_qs(url.query).get("path", [""])[0]
                path = sources.get(name)
                if path is None or path.resolve() != ROOT.resolve() / name or path.is_symlink():
                    status, body = 404, b"Source not in review snapshot"
                else:
                    body = source_page(path, hashes.get(name))
            else:
                status, body = 404, b"Not found"
            self.send_response(status)
            for key, value in {
                "Content-Type": kind,
                "Content-Length": str(len(body)),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "frame-ancestors 'none'",
                "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin",
            }.items():
                self.send_header(key, value)
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def log_message(self, _format, *_args):
            pass

    return Handler


def serve(output, snapshot, port):
    if not 1024 <= port <= 65535:
        raise ValueError("审查端口须在 1024–65535 之间")
    with ThreadingHTTPServer(("127.0.0.1", port), handler_for(output, snapshot, port)) as server:
        print(f"本地只读审查入口：http://127.0.0.1:{port}（Ctrl+C 关闭；不连接业务库）", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("审查入口已关闭")
