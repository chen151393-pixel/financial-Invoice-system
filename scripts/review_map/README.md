# 本地代码与数据库审查工具

操作与范围以[审查地图说明](../../docs/code-review-map.md)为准；本目录只做离线结构读取与回环只读展示，不进入正式应用启动链。

- `sources.py`：后端 AST 定位、实体别名、字段引用、门面与事件入口；前端只做文件索引。
- `catalog.py`：SQLAlchemy 字段、约束、索引与有证据的逻辑引用。
- `snapshot.py`：复用现有迁移映射，记录 Git 范围并检查生成期间结构指纹一致。
- `database_snapshot.py`：校验并对照已导出的结构，不连接数据库。
- `mysql_schema.py` / `export_mysql.py`：由操作者显式选择 SSH 与容器的只读元数据导出，不读取业务行。
- `render.py` / `assets/`：按视图拆分的离线界面，最终按实际脚本文本计算 CSP 摘要。
- `server.py`：仅回环访问、来源白名单和逐行源码展示，拒绝配置路径与任意目录访问。
- `__main__.py`：生成、检查、新鲜度验证和服务入口。

针对性验证位于 `backend/tests/test_review_map.py`。字段备注是展示依据，不能被这个工具提升为业务规则或自动生成数据库写操作。
