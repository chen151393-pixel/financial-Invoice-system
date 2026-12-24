"""task 模块对外门面：其他模块唯一可以导入的文件。

open_lines(connection, purchase_line_ids=None, lock=False)
    有效任务行（应开、已收、单位）及所属任务（供应商、采购公司、币种、报关单）。
    purchase_line_ids 为 None 时返回全部未结束（open / partial）的行，供 matching 生成比对建议。
    lock=True 时在调用方事务中按"任务 → 任务行"顺序加锁，供 matching 确认分配时使用。

unbound_notify_suppliers(connection, tasks)
    待通知供应商节点中、供应商未绑定企微开票群的任务汇总（家数、任务数、前 5 家名称），供工作台提醒。

archived_declaration_files(connection, declaration_ids, doc_type="customs_declaration")
    报关资料归档现状 {报关单 ID: {status, files}}，供 settlement 把已归档的报关单放入结汇资料包；只读，不触发下载。
"""

from .dto.upload_scope_dto import TaskUploadScope

# 开票跟进节点（与任务台一致）
from .policy.board_policy import NODE_LABELS, NODES

# 业务状态（只读汇总）：任务状态 → 业务状态；报关单取当前任务中最慢的阶段
from .policy.stage_policy import STAGE_LABELS, STAGES, declaration_stage, task_stage
from .service.declaration_file_reader import archived_declaration_files
from .service.ecommerce_archive_reader import ecommerce_archive_heads
from .service.review_task_reader import review_task_outcomes as review_task_outcomes
from .service.task_line_reader import active_line_ids as active_line_ids
from .service.task_line_reader import open_lines
from .service.task_line_reader import related_line_ids as related_line_ids
from .service.upload_scope_reader import upload_targets
from .service.workbench_reader import unbound_notify_suppliers, workbench_tasks


def owner_at_time(connection, task_id, occurred_at):
    """任务在业务事实发生时的负责人快照；occurred_at 为 UTC 无时区时间。

    无归属或交接前历史未知时 member_id 为空，不能以供应商当前人员倒填 KPI。
    本接口仅提供归属事实，不定义 KPI 指标、权重或评分。
    """
    from .dao.task_owner_dao import at_time

    row = at_time(connection, task_id, occurred_at)
    return (
        {key: row[key] for key in ("member_id", "member_name", "owner_version_id", "effective_at")}
        if row
        else None
    )


__all__ = [
    "TaskUploadScope",
    "upload_targets",
    "ecommerce_archive_heads",
    "owner_at_time",
    "open_lines",
    "workbench_tasks",
    "unbound_notify_suppliers",
    "archived_declaration_files",
    "STAGES",
    "STAGE_LABELS",
    "declaration_stage",
    "task_stage",
    "NODES",
    "NODE_LABELS",
]
