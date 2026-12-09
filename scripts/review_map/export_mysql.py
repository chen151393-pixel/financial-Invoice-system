"""显式指定 SSH 与容器后，向容器标准输入传入只读元数据导出程序。"""

import argparse
import json
import re
import subprocess
from pathlib import Path

from backend.core.config import ROOT


def main():
    parser = argparse.ArgumentParser(description="只读导出目标 MySQL 的结构，不读取业务行、连接串或密钥正文")
    parser.add_argument("--ssh", required=True, help="已配置认证的 SSH 目标，例如 root@服务器或 SSH 配置名称")
    parser.add_argument("--container", required=True, help="目标应用容器名")
    parser.add_argument("--identity-file", type=Path, help="可选：现有 SSH 私钥文件路径，不读取或输出正文")
    parser.add_argument("--label", default="目标 MySQL 只读结构快照")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/review-map/database-schema.json")
    args = parser.parse_args()
    if args.ssh.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_.@:\[\]-]+", args.ssh):
        parser.error("SSH 目标只能是主机、user@主机或配置名称，不能包含空白或额外命令")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.container):
        parser.error("容器名称只能包含字母、数字、点、下划线及短横线")
    command = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8"]
    if args.identity_file:
        command += ["-i", str(args.identity_file), "-o", "IdentitiesOnly=yes"]
    command += ["--", args.ssh, f"docker exec -i {args.container} python -"]
    source = Path(__file__).with_name("mysql_schema.py").read_bytes()
    try:
        result = subprocess.run(command, input=source, capture_output=True, check=False, timeout=60)
    except subprocess.TimeoutExpired:
        parser.exit(1, "目标结构导出超时，未覆盖上次快照\n")
    if result.returncode:
        parser.exit(1, "目标结构导出失败，请检查现有 SSH 认证、容器及元数据权限；未覆盖上次快照\n")
    try:
        payload = json.loads(result.stdout.decode("utf8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        parser.exit(1, "目标未返回有效结构 JSON，未覆盖上次快照\n")
    if payload.get("meta", {}).get("businessRowsRead") is not False:
        parser.exit(1, "目标未返回预期的只读结构快照，未覆盖上次文件\n")
    payload["meta"]["label"] = args.label
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf8", newline="\n")
    print(f"已导出结构：{len(payload['tables'])} 张表；迁移 {payload['meta']['schemaRevision']}；不含业务行")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
