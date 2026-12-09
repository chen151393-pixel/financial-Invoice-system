"""单文件离线审查页；嵌入结构化信息与本地资源，不加载 CDN。"""

import base64
import hashlib
import json
import re
from pathlib import Path

from backend.core.config import ROOT

ASSETS = Path(__file__).resolve().parent / "assets"
SCRIPTS = (
    "bootstrap.js",
    "core.js",
    "relation-graph.js",
    "table-view.js",
    "module-view.js",
    "event-view.js",
    "issue-view.js",
    "database-view.js",
    "app.js",
)


def inline_json(value):
    # 即便字段备注包含 </script> 或 HTML，也只能作为 JSON 文本，不能退出数据节点执行代码。
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def digest(text):
    return "sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf8")).digest()).decode("ascii")


def render(snapshot):
    css = (
        (ROOT / "frontend/src/shared/styles/tokens.css").read_text(encoding="utf8")
        + "\n"
        + (ASSETS / "review.css").read_text(encoding="utf8")
    )
    js = "\n".join((ASSETS / name).read_text(encoding="utf8") for name in SCRIPTS)
    data = inline_json(snapshot)
    template = (ASSETS / "index.html").read_text(encoding="utf8")
    for key, value in {"__CSS__": css, "__DATA__": data, "__JS__": js}.items():
        template = template.replace(key, value)
    # CSP 校验包含模板缩进与换行，必须对最终标签内文本取摘要，而非原资源文件。
    styles = re.findall(r"<style>(.*?)</style>", template, re.S)
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", template, re.S)
    script_hashes = " ".join(f"'{digest(value)}'" for value in scripts)
    style_hashes = " ".join(f"'{digest(value)}'" for value in styles)
    policy = f"default-src 'none'; script-src {script_hashes}; style-src {style_hashes}; connect-src 'none'; base-uri 'none'; form-action 'none'"
    return template.replace("__POLICY__", policy)
