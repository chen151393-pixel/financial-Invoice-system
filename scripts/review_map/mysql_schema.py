"""在目标容器内执行的只读结构导出程序；可通过 SSH 标准输入运行。"""

import json
from datetime import datetime, timezone

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from backend.core.config import load_settings
from backend.core.database import make_business_engine


def export():
    engine = make_business_engine(load_settings().business_database_url)
    if engine is None:
        raise SystemExit("目标未配置业务 MySQL，未导出结构")
    tables = []
    try:
        with engine.connect() as connection:
            inspector = inspect(connection)
            revision = connection.execute(text("SELECT version_num FROM schema_version")).scalar_one()
            version = connection.execute(text("SELECT VERSION()")).scalar_one()
            for name in sorted(inspector.get_table_names()):
                fields = [
                    {
                        "name": c["name"],
                        "type": str(c["type"].compile(dialect=engine.dialect)),
                        "nullable": c["nullable"],
                        "comment": c.get("comment") or "",
                    }
                    for c in inspector.get_columns(name)
                ]
                foreign_keys = [
                    {
                        "name": fk["name"],
                        "fields": fk["constrained_columns"],
                        "target": fk["referred_table"],
                        "targetFields": fk["referred_columns"],
                        "onDelete": fk.get("options", {}).get("ondelete"),
                        "onUpdate": fk.get("options", {}).get("onupdate"),
                    }
                    for fk in inspector.get_foreign_keys(name)
                ]
                indexes = [
                    {"name": index["name"], "fields": index["column_names"], "unique": bool(index["unique"])}
                    for index in inspector.get_indexes(name)
                ]
                tables.append(
                    {
                        "name": name,
                        "comment": inspector.get_table_comment(name).get("text") or "",
                        "fields": fields,
                        "primaryKey": inspector.get_pk_constraint(name).get("constrained_columns") or [],
                        "foreignKeys": foreign_keys,
                        "indexes": indexes,
                    }
                )
    except SQLAlchemyError:
        raise SystemExit("只读结构导出失败，请检查目标 MySQL 配置及元数据读取权限；未导出业务数据") from None
    finally:
        engine.dispose()
    print(
        json.dumps(
            {
                "meta": {
                    "label": "目标 MySQL 只读结构快照",
                    "capturedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "schemaRevision": revision,
                    "databaseVersion": version,
                    "businessRowsRead": False,
                },
                "tables": tables,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    export()
