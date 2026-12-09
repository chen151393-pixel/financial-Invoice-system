"""附加已导出的只读库结构；仅对照声明，不连接数据库或生成修改 SQL。"""

import hashlib
import json
import re


def canonical_type(value):
    charset = re.search(r"\bCHARACTER SET\s+(\w+)", value, re.I)
    collation = re.search(r"\bCOLLATE\s+(\w+)", value, re.I)
    # 排序规则已经唯一确定字符集时，反射多出的同字符集显式声明不是类型变化。
    if charset and collation and collation.group(1).lower().startswith(charset.group(1).lower() + "_"):
        value = re.sub(r"\s+CHARACTER SET\s+\w+", "", value, flags=re.I)
    value = re.sub(r"\s+COLLATE\s+\w+", "", value, flags=re.I)
    value = re.sub(r"\s+", "", value.upper())
    value = re.sub(r"^INTEGER", "INT", value)
    value = re.sub(r"^NUMERIC", "DECIMAL", value)
    value = re.sub(r"^(?:BOOL|BOOLEAN)$", "TINYINT(1)", value)
    # MySQL 整数显示宽度不改变存储范围；保留 TINYINT(1) 的布尔显示差异及 UNSIGNED。
    return re.sub(r"^(BIGINT|INT|SMALLINT|MEDIUMINT)\(\d+\)", r"\1", value)


def compare(code_tables, database_tables):
    code = {t["name"]: t for t in code_tables}
    database = {t["name"]: t for t in database_tables}
    changes = []
    for name in sorted(code.keys() & database.keys()):
        left = {f["name"]: f for f in code[name]["fields"]}
        right = {f["name"]: f for f in database[name]["fields"]}
        for field in sorted(left.keys() - right.keys()):
            changes.append(
                {"table": name, "field": field, "kind": "code_only", "code": left[field], "database": None}
            )
        for field in sorted(right.keys() - left.keys()):
            changes.append(
                {
                    "table": name,
                    "field": field,
                    "kind": "database_only",
                    "code": None,
                    "database": right[field],
                }
            )
        for field in sorted(left.keys() & right.keys()):
            for key in ("type", "collation", "nullable", "comment"):
                a, b = (
                    (effective_collation(left[field]), effective_collation(right[field]))
                    if key == "collation"
                    else (left[field].get(key), right[field].get(key))
                )
                same = canonical_type(a) == canonical_type(b) if key == "type" else a == b
                if not same:
                    changes.append({"table": name, "field": field, "kind": key, "code": a, "database": b})
    return {
        "onlyInCode": sorted(code.keys() - database.keys()),
        "onlyInDatabase": sorted(database.keys() - code.keys()),
        "fields": changes,
    }


def effective_collation(field):
    match = re.search(r"\bCOLLATE\s+(\w+)", field["type"], re.I)
    return (field.get("collation") or (match.group(1) if match else "")).lower() or None


def load(path, code_tables):
    raw = path.read_bytes()
    payload = json.loads(raw.decode("utf8"))
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("meta"), dict)
        or payload["meta"].get("businessRowsRead") is not False
    ):
        raise ValueError("库结构快照必须明确 businessRowsRead=false，只接受不含业务行的结构导出")
    if not isinstance(payload.get("tables"), list):
        raise ValueError("库结构快照缺少 tables 数组")
    allowed_meta = {
        k: payload["meta"].get(k)
        for k in ("label", "capturedAt", "schemaRevision", "databaseVersion", "businessRowsRead")
    }
    # 明确白名单：不把输入 JSON 中任意未知属性、连接串或数据行附带进审查页面。
    tables = []
    names = set()
    for table in payload["tables"]:
        if not isinstance(table, dict) or not isinstance(table.get("fields"), list):
            raise ValueError("库结构快照的表必须提供 fields 数组")
        name = table.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or name in names:
            raise ValueError("库结构快照存在非法或重复表名")
        names.add(name)
        fields = []
        field_names = set()
        for field in table.get("fields", []):
            if (
                not isinstance(field.get("name"), str)
                or field["name"] in field_names
                or not isinstance(field.get("type"), str)
                or not isinstance(field.get("nullable"), bool)
            ):
                raise ValueError(f"库结构快照 {name} 的字段定义缺失、重复或类型无效")
            field_names.add(field["name"])
            fields.append(
                {
                    "name": field["name"],
                    "type": field["type"],
                    "nullable": field["nullable"],
                    "comment": str(field.get("comment") or ""),
                }
            )
        primary = identifiers(table.get("primaryKey") or [])
        foreign_keys = []
        for fk in table.get("foreignKeys", []):
            fk_fields = identifiers(fk["fields"])
            target_fields = identifiers(fk["targetFields"])
            if len(fk_fields) != len(target_fields) or not isinstance(fk.get("target"), str):
                raise ValueError(f"{name} 的复合外键列数不一致或缺少目标")
            foreign_keys.append(
                {
                    "name": str(fk.get("name") or "未命名"),
                    "fields": fk_fields,
                    "target": fk["target"],
                    "targetFields": target_fields,
                    "onDelete": fk.get("onDelete"),
                    "onUpdate": fk.get("onUpdate"),
                }
            )
        indexes = []
        for index in table.get("indexes", []):
            if not isinstance(index.get("unique"), bool):
                raise ValueError(f"{name} 的索引必须明确 unique 布尔值")
            indexes.append(
                {
                    "name": str(index.get("name") or "未命名"),
                    "fields": identifiers(index["fields"]),
                    "unique": index["unique"],
                }
            )
        tables.append(
            {
                "name": name,
                "comment": str(table.get("comment") or ""),
                "fields": fields,
                "primaryKey": primary,
                "foreignKeys": foreign_keys,
                "indexes": indexes,
            }
        )
    return {
        "meta": allowed_meta,
        "tables": tables,
        "comparison": compare(code_tables, tables),
        "fileSha256": hashlib.sha256(raw).hexdigest(),
        "inputFile": str(path.resolve()),
    }


def identifiers(value):
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", item) for item in value
    ):
        raise ValueError("主键、外键及索引字段必须是标识符数组，不接受数据行或任意对象")
    return value
