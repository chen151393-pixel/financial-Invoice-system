"""开票跟进：先按轻量任务头分组和计数，完整明细与来源校验只装载当前页。"""

from collections import Counter

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError

from ..dao import notification_dao, supplier_task_dao, task_dao, task_owner_dao
from ..dto.notification_group_dto import SELECTION_LIMIT
from ..mapper import task_mapper
from ..policy.board_policy import (
    ECOMMERCE_HINTS,
    NODE_HINTS,
    NODE_LABELS,
    NODES,
    declaration_key,
    next_action,
    pending_materials,
)
from ..policy.business_line_policy import availability
from ..policy.notification_group_policy import member_revision, record_block
from ..policy.supplier_task_policy import board_item as merge_board_item
from ..policy.supplier_task_policy import steps_and_node
from ..policy.task_policy import OPEN_STATUSES
from ..vo.capability import Capability
from ..vo.notification_vo import NotificationBatchTarget
from ..vo.task_vo import BoardItem, BoardMember, BoardNode, TaskBoard
from .board_facts import board_facts
from .board_reminders import apply_invoice_file_reminders
from .task_service import READ_ERROR


class TaskBoardService:
    def __init__(self, engine, directory, queries):
        # queries：TaskService，复用供应商、子采购等名称解析与供应商筛选选项
        self.engine, self.directory, self.queries = engine, directory, queries

    def browse(self, query):
        found = (
            self.directory.search(query.keyword) if query.keyword else {"supplier_ids": [], "order_ids": []}
        )
        offset = (query.page - 1) * query.pageSize
        declaration_no = query.declarationNo or query.recordNo
        purchase_order_no = query.purchaseOrderNo if not query.containerNo else ""
        filters = (
            self.directory.search_task_filters(
                supplier_name=query.supplierName,
                purchase_order_no=purchase_order_no,
                declaration_no=declaration_no,
                container_no=query.containerNo,
                company_name=query.companyName,
            )
            if any(
                (query.supplierName, purchase_order_no, declaration_no, query.containerNo, query.companyName)
            )
            else {}
        )
        declaration_ids = (
            set(self.directory.declaration_ids_created(query.createdFrom, query.createdTo))
            if query.createdFrom
            else None
        )
        try:
            with self.engine.connect() as connection:
                if query.stage:
                    declaration_ids = self.queries.filter_declarations_by_stage(
                        connection, query.stage, declaration_ids
                    )
                where = task_dao.conditions(
                    scope="current",
                    account="",
                    keyword=query.keyword,
                    supplier_ids=found["supplier_ids"],
                    order_ids=found["order_ids"],
                    supplier_id=int(query.supplierId) if query.supplierId else None,
                    declaration_ids=declaration_ids,
                    record_no="" if query.declarationNo else query.recordNo,
                    trade_ids=filters.get("trade_ids"),
                    logistics_ids=filters.get("logistics_ids"),
                    container_ids=filters.get("container_ids"),
                    company_ids=filters.get("company_ids"),
                    logistics_title_ids=filters.get("logistics_title_ids"),
                    matching_supplier_ids=filters.get("supplier_ids"),
                    matching_order_ids=filters.get("order_ids"),
                    business_line=query.businessLine,
                )
                return self._grouped_board(connection, query, where, offset)
        except SQLAlchemyError:
            raise ApiError(503, READ_ERROR) from None

    def _grouped_board(self, connection, query, where, offset):
        supplier_mode = query.groupBy == "supplier"
        rows = task_dao.by_statuses(connection, where, (*OPEN_STATUSES, "completed"), heads_only=True)
        open_rows = [row for row in rows if row["status"] != "completed"]
        done_rows = [row for row in rows if row["status"] == "completed"]
        if supplier_mode:
            # 供应商详情和合并通知按完整办理范围校验，不能只取分页后的成员。
            open_rows = supplier_task_dao.expand(connection, open_rows, heads_only=True)
            done_rows = supplier_task_dao.expand(connection, done_rows, completed=True, heads_only=True)
        groups = {}
        for row in open_rows + done_rows:
            identity = supplier_task_dao.identity(row) if supplier_mode else declaration_key(row)
            key = (identity, row["status"] == "completed")
            groups.setdefault(key, []).append(row)
        facts = board_facts(connection, open_rows, node_only=True)
        nodes = {}
        for key, members in groups.items():
            if key[1]:
                nodes[key] = "done"
                continue
            steps = [facts[row["id"]]["steps"] for row in members]
            _, nodes[key] = steps_and_node(steps, members[0]["business_line"])
        counts = Counter(nodes.values())
        ecommerce = query.businessLine == "ecommerce"
        hints = ECOMMERCE_HINTS if ecommerce else NODE_HINTS
        selected = (
            [key for key in groups if nodes[key] == query.node]
            if query.node
            else [key for key in groups if query.stage or nodes[key] != "done"]
        )
        selected.sort(
            key=lambda key: (
                min(row["created_at"] for row in groups[key]),
                min(row["id"] for row in groups[key]),
            ),
            reverse=query.node == "done",
        )
        page_keys = selected[offset : offset + query.pageSize]
        page_ids = [row["id"] for key in page_keys for row in groups[key]]
        page_rows = task_dao.by_ids(connection, page_ids)
        loaded = {row["id"]: row for row in page_rows}
        facts.update(board_facts(connection, [r for r in page_rows if r["id"] not in facts], node_only=True))
        facts = board_facts(connection, page_rows, node_facts=facts)
        lines = [line for row in page_rows for line in facts[row["id"]]["lines"]]
        names = self.queries.names(page_rows, lines)
        apply_invoice_file_reminders(
            connection, page_rows, facts, names, reader=self.queries.invoice_files_reader
        )
        contacts = notification_dao.latest_sent_by_tasks(connection, page_ids)
        owners = task_owner_dao.names_by_tasks(
            connection, [row["id"] for row in page_rows if row["business_line"] == "ecommerce"]
        )
        items = [
            self._card(
                [loaded[row["id"]] for row in groups[key]], facts, names, contacts, owners, supplier_mode
            )
            for key in page_keys
        ]
        return TaskBoard(
            selectionLimit=SELECTION_LIMIT,
            businessLine=query.businessLine,
            availability=availability(query.businessLine),
            nodes=[
                BoardNode(key=key, label=NODE_LABELS[key], hint=hints[key], count=counts[key])
                for key in NODES
                if not ecommerce or key != "documents" or counts[key]
            ],
            openTotal=sum(node != "done" for node in nodes.values()),
            items=items,
            suppliers=self.queries.supplier_options(
                task_dao.supplier_ids(connection, "", business_line=query.businessLine)
            ),
            total=len(selected),
            page=query.page,
            pageSize=query.pageSize,
            pages=max(1, (len(selected) + query.pageSize - 1) // query.pageSize),
        )

    def _card(self, rows, facts, names, contacts, owners, supplier_mode):
        items = {
            row["id"]: self._item(
                row, facts[row["id"]], names, contacts.get(row["id"]), owners.get(row["id"])
            )
            for row in rows
        }
        members = None
        if not supplier_mode and rows[0]["business_line"] == "ecommerce":
            suppliers = {}
            for row in rows:
                suppliers.setdefault(supplier_task_dao.identity(row), []).append(row["id"])
            members = []
            for ids in suppliers.values():
                item = items[ids[0]]
                if len(ids) > 1:
                    item = merge_board_item(
                        [items[task_id] for task_id in ids],
                        [line for task_id in ids for line in facts[task_id]["lines"]],
                        supplier_mode=True,
                        supplier_count=1,
                    )
                member = BoardMember.model_validate(item, from_attributes=True)
                if len(ids) > 1:
                    member.notifyMemberIds = [str(task_id) for task_id in ids]
                members.append(member)
        return merge_board_item(
            list(items.values()),
            [line for row in rows for line in facts[row["id"]]["lines"]],
            supplier_mode=supplier_mode,
            supplier_count=len({row["supplier_id"] or -row["id"] for row in rows}),
            members=members,
        )

    def _item(self, row, fact, names, contact, owner):
        node = fact["node"]
        # 来源变化的任务不能登记；未决企微通知等其余条件在提交时逐个复核
        block = record_block(row, fact)
        summary = task_mapper.summary(row, fact["lines"], names, contact)
        summary.purchaseOwner = owner
        return BoardItem(
            task=summary,
            steps=fact["steps"],
            currentNode=node,
            currentLabel=NODE_LABELS[node],
            nextAction=next_action(node, fact["missing"]),
            blockedReason=fact["blocked"],
            missing=fact["missing"],
            reminders=fact["reminders"],
            pendingMaterials=pending_materials(node, fact["missing"], fact["reminders"]),
            notifyRecord=Capability(allowed=not block, reason=block or "线下通知供应商后可勾选批量登记。"),
            notifyTargets=[
                NotificationBatchTarget(
                    id=summary.id,
                    supplier=summary.supplier,
                    recordNumber=summary.declarationNumber
                    if row["business_line"] == "ecommerce"
                    else summary.recordNumber,
                    orderNumbers=summary.orderNumbers,
                )
            ]
            if not block
            else [],
            notifyScopeRevision=member_revision(row, fact),
        )
