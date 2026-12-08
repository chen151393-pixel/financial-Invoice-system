"""运维定向补存子采购合同；不清空任务、不绕过当前审核依据、不覆盖现存异文文件。"""

import base64
import hashlib
import json
import os
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.core.xlsx_archive import check_xlsx_archive

from ..dao import (
    contract_job_dao,
    document_dao,
    event_dao,
    notification_dao,
    notification_delivery_dao,
    task_dao,
    task_line_dao,
)
from ..policy.contract_name_policy import supplier_filename_name
from ..policy.delivery_policy import ACTIVE
from .basis_guard import require_current
from .contract_lock import BUSY_REASON, contract_lock
from .task_status_service import change_status

TASK_IDENTITY = (
    "id",
    "review_id",
    "review_revision",
    "ns_account",
    "customs_declaration_id",
    "record_no",
    "supplier_id",
    "company_id",
    "currency",
)
ACTOR = "maintenance:contract-recovery"


def valid_content(content, extension):
    if extension == ".pdf":
        return content.startswith(b"%PDF-")
    if extension != ".xlsx":
        return False
    try:
        check_xlsx_archive(content)
        with ZipFile(BytesIO(content)) as archive:
            return {"[Content_Types].xml", "xl/workbook.xml"} <= set(archive.namelist()) and (
                archive.testzip() is None
            )
    except (ApiError, BadZipFile, RuntimeError, ValueError):
        # 缓存损坏、宏或非工作簿 ZIP 均拒绝，不能改后缀后冒充合同归档。
        return False


def serial(value):
    """数据库快照只含业务字段；日期和 Decimal 转字符串，不转换金额精度。"""
    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


def write_json(path, value):
    """仅用于本次运维证据；先落盘再原子发布，避免中断留下半个 JSON。"""
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)


class ContractRecoveryService:
    def __init__(self, engine, directory, contracts, archive):
        self.engine, self.directory = engine, directory
        self.contracts, self.archive = contracts, archive

    def _guard(self, connection, task):
        if task["status"] not in {"documents_pending", "notify_pending"}:
            raise ApiError(409, "任务已换版、通知或进入收票阶段，超出本次修复范围")
        require_current(connection, task["id"])
        latest = notification_dao.latest(connection, task["id"])
        if latest and latest["status"] == "sent":
            raise ApiError(409, "任务已有发送记录，保留原记录，请单独核对")
        if notification_delivery_dao.overlapping(connection, task["id"], ACTIVE):
            raise ApiError(409, "存在未决企微通知，请先核实发送结果")

    def inspect(self, target, account=""):
        orders = self.directory.orders_by_number(target["orderNo"])
        with self.engine.connect() as connection:
            candidates = task_dao.by_ids(
                connection,
                task_dao.current_ids_by_orders(connection, [order["id"] for order in orders]),
            )
        candidates = [
            task
            for task in candidates
            if task["record_no"] == target["recordNo"] and (not account or task["ns_account"] == account)
        ]
        names = self.directory.describe(
            supplier_ids=[task["supplier_id"] for task in candidates],
            company_ids=[task["company_id"] for task in candidates],
        )
        candidates = [
            task
            for task in candidates
            if names["suppliers"].get(task["supplier_id"], {}).get("name") == target["supplier"]
            and names["companies"].get(task["company_id"]) == target["company"]
            and task["currency"] == "CNY"
        ]
        if len(candidates) != 1:
            raise ApiError(409, f"未找到唯一的当前任务（匹配 {len(candidates)} 个），请核对账套与名单")
        task = candidates[0]
        with self.engine.connect() as connection:
            self._guard(connection, task)
            lines = task_line_dao.by_tasks(connection, [task["id"]])
            ids = {line["purchase_order_id"] for line in lines} & {order["id"] for order in orders}
            if len(ids) != 1:
                raise ApiError(409, "任务中的同编号子采购单不唯一")
            order_id = ids.pop()
            document = document_dao.get(connection, task["id"], order_id)
            job = contract_job_dao.by_task(connection, task["id"]).get(order_id)
        return {
            "target": target,
            "taskId": task["id"],
            "orderId": order_id,
            "account": task["ns_account"],
            "action": "skip" if self._good(document) else "repair",
            "before": serial({"task": task, "document": document, "job": job}),
        }

    def _good(self, document):
        if not document or document["status"] != "archived" or not document["archive_path"]:
            return False
        root = self.archive.root.resolve(strict=True)
        path = Path(document["archive_path"]).resolve()
        if not path.is_relative_to(root):
            raise ApiError(409, "原归档路径不在当前共享目录内，未读取或修改该文件")
        if not path.exists():
            return False
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != document["sha256"]:
            raise ApiError(409, "原归档文件仍在但与数据库摘要不同，保留文件，请人工核对")
        return True

    def _check_snapshot(self, row, task, document):
        before = row["before"]
        if any(serial(task[key]) != before["task"][key] for key in TASK_IDENTITY):
            raise ApiError(409, "任务身份或审核版本已变化，请重新预览")
        if serial(document) != before["document"]:
            raise ApiError(409, "合同记录自预览后已变化，请使用新目录重新预览")

    def _candidate(self, row, run_dir, run_id):
        path = run_dir / f"candidate-{row['taskId']}-{row['orderId']}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            contract = self.contracts.download(
                row["target"]["orderNo"], row["target"]["supplier"], row["target"]["recordNo"]
            )
            data = {
                "runId": run_id,
                "taskId": row["taskId"],
                "orderId": row["orderId"],
                "environment": contract["environment"],
                "ns_id": contract["ns_id"],
                "extension": contract.get("extension", ".pdf"),
                "sha256": hashlib.sha256(contract["content"]).hexdigest(),
                "contentBase64": base64.b64encode(contract["content"]).decode("ascii"),
            }
            write_json(path, data)
        content = base64.b64decode(data["contentBase64"], validate=True)
        # 旧候选缓存只保存 PDF，没有 extension；按原格式兼容，不能重新下载覆盖。
        extension = data.get("extension", ".pdf")
        if (
            data["runId"] != run_id
            or data["taskId"] != row["taskId"]
            or data["orderId"] != row["orderId"]
            or data["environment"] != self.contracts.environment
            or len(content) > 10 * 1024 * 1024
            or hashlib.sha256(content).hexdigest() != data["sha256"]
            or not valid_content(content, extension)
        ):
            raise ApiError(409, "本次下载缓存校验失败，未写入共享盘或数据库")
        return {**data, "extension": extension}, content

    def recover(self, row, run_dir, run_id, operator):
        with contract_lock(self.engine, f"{row['taskId']}:{row['orderId']}") as acquired:
            if not acquired:
                raise ApiError(409, BUSY_REASON)
            current = self.inspect(row["target"], row["account"])
            if (current["taskId"], current["orderId"]) != (row["taskId"], row["orderId"]):
                raise ApiError(409, "当前任务已变化，请重新预览")
            if current["action"] == "skip":
                return {"status": "skipped", "reason": "文件存在且摘要一致"}
            self._check_snapshot(row, current["before"]["task"], current["before"]["document"])
            candidate, content = self._candidate(row, run_dir, run_id)
            declaration = self.directory.declarations(
                [current["before"]["task"]["customs_declaration_id"]]
            ).get(current["before"]["task"]["customs_declaration_id"])
            if not declaration or declaration["record_no"] != row["target"]["recordNo"]:
                raise ApiError(409, "报关单归档依据缺失或编号不符")
            # 先保存并校验真实文件；失败不清除原摘要、不修改原归档状态。
            path, filename = self.archive.save(
                declaration,
                row["target"]["orderNo"],
                supplier_filename_name(row["target"]["supplier"]),
                content,
                candidate["extension"],
            )
            with self.engine.connect() as connection:
                others = document_dao.by_task(connection, row["taskId"])
            verified = {
                doc["purchase_order_id"]: serial(doc)
                for doc in others
                if doc["purchase_order_id"] != row["orderId"] and self._good(doc)
            }
            self._commit(row, candidate, path, filename, verified, run_id, operator)
            return {"status": "repaired", "path": path, "sha256": candidate["sha256"]}

    def _commit(self, row, candidate, path, filename, verified, run_id, operator):
        with transaction(self.engine, "task") as connection:
            task = task_dao.get(connection, row["taskId"], lock=True)
            if task is None:
                raise ApiError(409, "任务已不存在，文件已保存，数据库未登记")
            self._guard(connection, task)
            document = document_dao.get(connection, row["taskId"], row["orderId"], lock=True)
            self._check_snapshot(row, task, document)
            now = datetime.now(UTC).replace(tzinfo=None)
            identity = {
                "ns_environment": candidate["environment"],
                "ns_file_id": candidate["ns_id"],
                "sha256": candidate["sha256"],
                "filename": filename,
            }
            document_id = (
                document["id"]
                if document
                else document_dao.insert_document(
                    connection,
                    {
                        "task_id": row["taskId"],
                        "purchase_order_id": row["orderId"],
                        "order_no": row["target"]["orderNo"],
                        **identity,
                    },
                    now,
                )
            )
            document_dao.update_document(
                connection,
                document_id,
                {
                    **identity,
                    "status": "archived",
                    "archive_path": path,
                    "archived_at": now,
                    "error_message": None,
                },
                now,
            )
            contract_job_dao.complete(connection, row["taskId"], row["orderId"], now)
            event_dao.append(
                connection,
                {
                    "task_id": row["taskId"],
                    "from_status": task["status"],
                    "to_status": task["status"],
                    "actor": ACTOR,
                    "event_type": "contract_recovered",
                    "reason": "清库后遗留文件冲突或共享盘原件被删除，定向补存子采购合同",
                    "details": {
                        "runId": run_id,
                        "operator": operator,
                        "orderNo": row["target"]["orderNo"],
                        "before": row["before"],
                        "after": {**identity, "archive_path": path},
                    },
                },
                now,
            )
            required = {
                line["purchase_order_id"] for line in task_line_dao.by_tasks(connection, [task["id"]])
            }
            # 文件读取在事务外完成；锁定任务后复核其他合同记录未变化，才使用其校验结果。
            good_orders = {
                doc["purchase_order_id"]
                for doc in document_dao.by_task(connection, task["id"])
                if verified.get(doc["purchase_order_id"]) == serial(doc)
            } | {row["orderId"]}
            if task["status"] == "documents_pending" and required and required <= good_orders:
                change_status(
                    connection, task, "notify_pending", ACTOR, "合同批量补存完成，全部子采购合同已归档", now
                )
