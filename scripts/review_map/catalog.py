"""实体结构与显式关联的审查模型；仅从实体、迁移和字段备注读取事实。"""

import re

from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlalchemy.dialects import mysql

REFERENCE = re.compile(r"(?:逻辑)?指向\s*`?([a-z][a-z0-9_]+)\.([a-z][a-z0-9_]*)`?")
DIALECT = mysql.dialect()


def schema_catalog(tables, entries, sources):
    result, relations, issues = [], [], []
    for name, table in sorted(tables.items()):
        definition = sources["definitions"].get(name, {})
        entry = entries.get(name)
        owner = name.split("_", 1)[0]
        if not table.comment:
            issues.append(issue("error", "table_comment", name, "缺少表中文说明"))
        if not definition:
            issues.append(issue("warning", "definition", name, "尚未定位到直接 Table 声明"))
        if entry is None or not entry.created_by:
            issues.append(issue("error", "migration", name, "实体没有对应的新建迁移"))
        if entry is not None and not entry.anchor:
            issues.append(issue("warning", "dictionary", name, "人工字段字典尚未登记该表"))
        fields = []
        for column in table.columns:
            if not column.comment:
                issues.append(issue("error", "column_comment", name, "缺少字段中文说明", column.name))
            fields.append(
                {
                    "name": column.name,
                    "type": str(column.type.compile(dialect=DIALECT)),
                    "comment": column.comment or "",
                    "collation": (
                        getattr(column.type.dialect_impl(DIALECT), "collation", None)
                        or table.dialect_options["mysql"].get("collate")
                    )
                    if isinstance(column.type, String)
                    else None,
                    "nullable": column.nullable,
                    "primary": column.primary_key,
                    "default": str(column.server_default.arg)
                    if column.server_default is not None and column.computed is None
                    else None,
                    "computed": str(column.computed.sqltext) if column.computed is not None else None,
                    "line": definition.get("columns", {}).get(column.name, definition.get("line")),
                    "directDefinition": column.name in definition.get("columns", {}),
                }
            )
        physical = set()
        for fk in sorted(table.foreign_key_constraints, key=lambda c: (c.name or "", tuple(c.column_keys))):
            target = fk.referred_table
            source_columns = [element.parent.name for element in fk.elements]
            target_columns = [element.column.name for element in fk.elements]
            relations.append(
                {
                    "from": name,
                    "to": target.name,
                    "fields": source_columns,
                    "targetFields": target_columns,
                    "kind": "foreign_key",
                    "name": fk.name or "未命名外键",
                    "evidence": "SQLAlchemy 外键约束",
                    "path": definition.get("path"),
                    "line": definition.get("line"),
                    "onDelete": fk.ondelete,
                    "onUpdate": fk.onupdate,
                }
            )
            physical.update(
                zip(source_columns, [target.name] * len(source_columns), target_columns, strict=True)
            )
            if owner != target.name.split("_", 1)[0]:
                issues.append(issue("error", "cross_module_fk", name, f"跨模块物理外键指向 {target.name}"))
        for column in table.columns:
            for target_name, target_column in REFERENCE.findall(column.comment or ""):
                if (column.name, target_name, target_column) in physical:
                    continue
                target = tables.get(target_name)
                if target is None or target_column not in target.c:
                    issues.append(
                        issue(
                            "warning",
                            "reference_target",
                            name,
                            f"注释声明 {target_name}.{target_column}，但当前实体中找不到目标",
                            column.name,
                        )
                    )
                    continue
                relations.append(
                    {
                        "from": name,
                        "to": target_name,
                        "fields": [column.name],
                        "targetFields": [target_column],
                        "kind": "comment_reference",
                        "name": "字段注释声明",
                        "evidence": column.comment,
                        "path": definition.get("path"),
                        "line": definition.get("columns", {}).get(column.name, definition.get("line")),
                        "onDelete": None,
                    }
                )
        indexes = [
            {
                "name": index.name,
                "unique": index.unique,
                "fields": [str(expr.compile(dialect=DIALECT)) for expr in index.expressions],
            }
            for index in sorted(table.indexes, key=lambda i: i.name or "")
        ]
        unique = [
            {"name": constraint.name, "fields": list(constraint.columns.keys())}
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        ]
        checks = [
            {"name": constraint.name, "sql": str(constraint.sqltext)}
            for constraint in table.constraints
            if isinstance(constraint, CheckConstraint)
        ]
        result.append(
            {
                "name": name,
                "module": owner,
                "comment": table.comment or "",
                "definition": definition,
                "fields": fields,
                "primaryKey": list(table.primary_key.columns.keys()),
                "indexes": indexes,
                "unique": sorted(unique, key=lambda i: i["name"] or ""),
                "checks": sorted(checks, key=lambda i: i["name"] or ""),
                "createdBy": entry.created_by if entry else [],
                "alteredBy": entry.altered_by if entry else [],
                "dictionaryAnchor": entry.anchor if entry else None,
                "uses": sources["uses"].get(name, []),
            }
        )
    return result, relations, issues


def issue(severity, code, table, message, field=None):
    return {"severity": severity, "code": code, "table": table, "field": field, "message": message}
