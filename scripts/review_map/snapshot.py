"""生成可追溯的当前源码快照；不读取 .env、密钥、业务行或线上数据库。"""

import hashlib
import json
import subprocess
from datetime import datetime, timezone

from backend.core.config import ROOT
from backend.migrations import schema_map

from .catalog import issue, schema_catalog
from .sources import scan

MODULE_LABELS = {
    "source": "来源数据",
    "review": "财务与海关核对",
    "task": "开票任务与通知",
    "invoice": "进项发票",
    "matching": "发票比对与分配",
    "sync": "同步与调度",
    "identity": "身份与权限",
    "writeback": "专用 NS 回写",
    "settlement": "收汇与结汇",
}


def input_paths(root=ROOT):
    paths = []
    for folder in ["backend/modules", "backend/migrations", "scripts/review_map"]:
        paths += [
            p
            for p in (root / folder).rglob("*")
            if p.is_file() and p.suffix in {".py", ".sql", ".ini", ".html", ".css", ".js"}
        ]
    paths += [
        root / p
        for p in [
            "backend/app.py",
            "backend/manage.py",
            "backend/core/config.py",
            "backend/core/schema.py",
            "backend/core/unit_labels.py",
            "backend/alembic.ini",
            "docs/mysql/current-data-dictionary.md",
            "frontend/src/shared/styles/tokens.css",
        ]
        if (root / p).is_file()
    ]
    paths += [
        p for p in (root / "frontend/src").rglob("*") if p.is_file() and p.suffix in {".ts", ".tsx", ".css"}
    ]
    return sorted(set(paths))


def fingerprint(root=ROOT):
    hasher = hashlib.sha256()
    for path in input_paths(root):
        hasher.update(path.relative_to(root).as_posix().encode("utf8") + b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def git_snapshot(root=ROOT):
    def git(*args):
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
        if result.returncode != 0:
            return None
        value = result.stdout.decode("utf8", errors="replace")
        return value if args[0] == "status" else value.strip()

    raw = git(
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--",
        "backend/modules",
        "backend/migrations",
        "backend/app.py",
        "backend/core/schema.py",
        "backend/core/unit_labels.py",
        "backend/core/config.py",
        "backend/manage.py",
        "backend/alembic.ini",
        "frontend/src",
        "scripts/review_map",
        "docs/mysql/current-data-dictionary.md",
    )
    return {
        "head": git("rev-parse", "HEAD"),
        "branch": git("branch", "--show-current"),
        "changes": [entry for entry in (raw or "").split("\0") if entry],
    }


def collect(root=ROOT):
    before = fingerprint(root)
    sources = scan(root)
    ordered = schema_map.revisions()
    entries, tables = schema_map.table_entries(ordered)
    catalog, relations, issues = schema_catalog(tables, entries, sources)
    heads = schema_map.heads()
    if len(heads) != 1:
        issues.append(
            issue("error", "migration_heads", "", f"迁移链存在 {len(heads)} 个最新版本，须保持单链")
        )
    for table in catalog:
        if table["module"] not in MODULE_LABELS:
            issues.append(issue("error", "table_owner", table["name"], "表名前缀没有对应的正式模块"))
    missing = sorted(set(sources["definitions"]) - set(tables))
    for table in missing:
        issues.append(
            issue("warning", "unregistered_entity", table, "发现 Table 声明但没有登记到当前实体元数据")
        )
    for dependency in sources["dependencies"]:
        if not dependency["public"]:
            issues.append({**issue("error", "private_import", "", "跨模块导入私有实现"), **dependency})
    version = git_snapshot(root)
    after = fingerprint(root)
    if before != after:
        raise ValueError("源码在生成期间发生变化，本次不保存混合快照；请重新运行 review:map")
    return {
        "schemaVersion": 1,
        "meta": {
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sourceFingerprint": after,
            "git": version,
            "latestMigration": ordered[-1].id if ordered else None,
            "databaseChecked": False,
            "scope": "当前工作区实体与离线迁移；含未提交内容，不代表正式库",
        },
        "modules": [{"code": code, "label": MODULE_LABELS[code]} for code in schema_map.MODULES],
        "tables": catalog,
        "relations": relations,
        "files": sources["files"],
        "dependencies": sources["dependencies"],
        "events": sources["events"],
        "migrations": [{"id": r.id, "summary": r.summary, "tables": sorted(r.tables)} for r in ordered],
        "migrationOnlyTables": [
            {"name": e.name, "createdBy": e.created_by, "alteredBy": e.altered_by}
            for e in entries.values()
            if e.name not in tables
        ],
        "issues": issues,
    }


def json_text(snapshot):
    return json.dumps(snapshot, ensure_ascii=False, sort_keys=True, indent=2)
