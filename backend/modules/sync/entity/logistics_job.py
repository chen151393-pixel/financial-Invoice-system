"""一轮当前状态查询及分页暂存；全部成功才发布来源保存事件。"""

from sqlalchemy import JSON, Column, ForeignKey, Index, Integer, String, Table, UniqueConstraint

from backend.core.schema import ID, TIMESTAMP, identifier, schema_metadata, table_options, timestamps

logistics_jobs = Table(
    "sync_logistics_jobs",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="作业主键"),
    Column("scope_key", identifier(64), nullable=False, comment="物流基础域名摘要，隔离环境"),
    Column(
        "protocol",
        identifier(32),
        nullable=False,
        server_default="returns-v1",
        comment="接口代际：returns-v1 旧回传；customs-final-v2 两表最终版",
    ),
    Column("request_id", identifier(36), nullable=False, comment="幂等请求编号"),
    Column("owner", identifier(190), nullable=False, comment="发起管理员身份"),
    Column("container_no", identifier(190), nullable=False, comment="柜号，空为当前全部资料"),
    Column("start_date", String(10), comment="实际装柜日期起，含当天；空为不按日期筛选"),
    Column("end_date", String(10), comment="实际装柜日期止，含当天；空为不按日期筛选"),
    Column("page_limit", Integer, nullable=False, comment="每页资料份数上限；旧回传历史按分组扫描"),
    Column("trigger_type", identifier(20), nullable=False, comment="manual 手动或 schedule 定时"),
    Column("phase", identifier(20), nullable=False, comment="作业状态：queued/running/completed/failed"),
    Column("cursor", String(4096), comment="本轮下一页游标，不是增量水位"),
    Column("page_count", Integer, nullable=False, comment="已暂存页数"),
    Column("read_count", Integer, nullable=False, comment="已读取资料份数"),
    Column("result", JSON, comment="来源对账统计，不含商品明细"),
    Column("error", String(500), comment="安全中文失败原因"),
    Column("finished_at", TIMESTAMP, comment="结束时间，UTC"),
    *timestamps(),
    UniqueConstraint("scope_key", "request_id", name="uq_sync_logistics_request"),
    Index("ix_sync_logistics_phase", "scope_key", "phase", "id"),
    comment="物流当前资料完整拉取作业",
    **table_options,
)

logistics_pages = Table(
    "sync_logistics_pages",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="暂存分页主键"),
    Column("job_id", ID, ForeignKey("sync_logistics_jobs.id"), nullable=False, comment="所属作业"),
    Column("page_no", Integer, nullable=False, comment="从零开始的页号"),
    Column("cursor_sha256", identifier(64), nullable=False, comment="请求游标摘要，用于检测循环"),
    Column("payload", JSON, nullable=False, comment="校验后的完整上游响应，保留字符串金额"),
    *timestamps(),
    UniqueConstraint("job_id", "page_no", name="uq_sync_logistics_page"),
    UniqueConstraint("job_id", "cursor_sha256", name="uq_sync_logistics_cursor"),
    comment="物流分页暂存与请求追踪证据，不代表有效来源",
    **table_options,
)
