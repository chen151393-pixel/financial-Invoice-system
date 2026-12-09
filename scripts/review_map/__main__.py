"""python -m scripts.review_map：离线生成、结构检查或快照新鲜度校验。"""

import argparse
from pathlib import Path

from backend.core.config import ROOT

from .render import render
from .snapshot import collect, fingerprint, json_text


def main():
    parser = argparse.ArgumentParser(description="只读生成代码与数据库审查地图，不连接业务库或外部系统")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "outputs/review-map", help="生成目录，默认 outputs/review-map"
    )
    parser.add_argument("--check", action="store_true", help="只检查源码结构与声明，不要求已生成产物")
    parser.add_argument("--verify-output", action="store_true", help="检查已生成快照是否对应当前源码")
    parser.add_argument("--serve", action="store_true", help="生成后在 127.0.0.1 启动只读审查入口")
    parser.add_argument("--port", type=int, default=5192)
    parser.add_argument(
        "--schema-snapshot", type=Path, help="附加只读导出的库结构 JSON；工具本身仍不连接数据库"
    )
    args = parser.parse_args()
    if args.verify_output:
        import json

        path = args.output / "review-map.json"
        if not path.is_file():
            parser.exit(1, "尚未生成审查地图，请先运行 npm.cmd run review:map\n")
        saved = json.loads(path.read_text(encoding="utf8"))
        if saved["meta"]["sourceFingerprint"] != fingerprint():
            parser.exit(1, "审查地图已过期，请重新运行 npm.cmd run review:map\n")
        if saved.get("databaseSnapshot"):
            import hashlib

            attached = saved["databaseSnapshot"]
            path = Path(attached["inputFile"])
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != attached["fileSha256"]:
                parser.exit(1, "附加的库结构快照已变化或缺失，请重新生成审查地图\n")
        print("审查快照与当前源码一致")
        return
    try:
        snapshot = collect()
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    if args.schema_snapshot:
        from .database_snapshot import load

        snapshot["databaseSnapshot"] = load(args.schema_snapshot, snapshot["tables"])
    errors = [item for item in snapshot["issues"] if item["severity"] == "error"]
    warnings = [item for item in snapshot["issues"] if item["severity"] == "warning"]
    print(
        f"当前工作区：{len(snapshot['tables'])} 张实体表，{sum(len(t['fields']) for t in snapshot['tables'])} 个字段，{len(snapshot['relations'])} 条显式关联；{len(errors)} 个错误，{len(warnings)} 个待审查项"
    )
    if args.check:
        for item in snapshot["issues"]:
            print(
                f"[{item['severity']}] {item.get('table') or item.get('path', '')}.{item.get('field') or ''} {item['message']}"
            )
        if errors:
            parser.exit(1, "结构检查未通过；不能通过删除断言或修改质量阈值隐藏问题\n")
        return
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "review-map.json").write_text(json_text(snapshot), encoding="utf8", newline="\n")
    (args.output / "index.html").write_text(render(snapshot), encoding="utf8", newline="\n")
    print(f"已生成：{args.output.resolve() / 'index.html'}")
    if args.serve:
        from .server import serve

        serve(args.output.resolve(), snapshot, args.port)


if __name__ == "__main__":
    main()
