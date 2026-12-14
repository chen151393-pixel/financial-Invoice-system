"""冻结通知依据与已校验合同字节，文件操作均在数据库事务之外。"""

import hashlib
import json
from pathlib import Path

from backend.core.errors import ApiError

from ..dao import document_dao, notification_dao, task_dao, task_line_dao
from ..policy.notification_policy import attachment_names
from . import notification_scope
from .basis_guard import reason as basis_reason
from .ecommerce_contract_context_reader import generate_contracts
from .supplier_scope_reader import group_for_task


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def evidence_warning(connection, row):
    members, _ = notification_scope.members(connection, row["task_id"], row["notification_id"])
    block = next((reason for task in members if (reason := basis_reason(connection, task["id"]))), "")
    snapshot = row["snapshot_json"]
    binding = group_for_task(connection, {"supplier_id": snapshot["supplierId"]})
    if (
        not binding
        or not binding["enabled"]
        or binding["version"] != row["group_binding_version"]
        or binding["chat_id"] != snapshot["chatId"]
    ):
        return block or "提交后供应商群绑定已变化；此回执仅证明原快照目标的发送事实，请人工核对"
    return block


def load(connection, task_id, *, lock_binding=False):
    task = task_dao.get(connection, task_id)
    if task is None:
        raise ApiError(404, "开票任务不存在")
    latest = notification_dao.latest(connection, task_id)
    members, scope = (
        notification_scope.members(connection, task_id, latest["id"]) if latest else ([task], None)
    )
    if scope and scope["taskId"] != task_id:
        raise ApiError(409, "该通知属于供应商合并通知，请从合并任务入口预览或发送")
    notification_scope.validate(connection, scope)
    notices = {member["id"]: notification_dao.latest(connection, member["id"]) for member in members}
    data = {
        "task": task,
        "latest": latest,
        "binding": group_for_task(connection, task, lock=lock_binding),
        "documents": [doc for member in members for doc in document_dao.by_task(connection, member["id"])],
        "lines": task_line_dao.by_tasks(connection, [member["id"] for member in members]),
        "scope": scope,
        "scopeTasks": members,
        "scopeNotices": notices,
    }
    return data


def snapshot(data, corp_id, group, files):
    task, latest, binding = data["task"], data["latest"], data["binding"]
    result = {
        "taskId": task["id"],
        "account": task.get("source_scope") or task["ns_account"],
        "businessLine": task["business_line"],
        "customsApprovalId": task.get("customs_approval_id"),
        "logisticsDeclarationId": task.get("logistics_declaration_id"),
        "supplierId": task["supplier_id"],
        "companyId": task["company_id"],
        "currency": task["currency"],
        "reviewRevision": task["review_revision"],
        "notificationId": latest["id"],
        "revision": latest["version"],
        "message": latest["content"],
        "bindingId": binding["id"],
        "groupRevision": binding["version"],
        "corpId": corp_id,
        "chatId": binding["chat_id"],
        "groupName": group["groupName"],
        "employee": group["employee"],
        "userid": group["userid"],
        "bases": [[row["purchase_line_id"], row["purchase_basis_id"]] for row in data["lines"]],
        "documents": [
            {
                "id": row["id"],
                "orderId": row["purchase_order_id"],
                "status": row["status"],
                "filename": row["filename"],
                "sha256": row["sha256"],
                "path": row["archive_path"],
            }
            for row in data["documents"]
        ],
        "files": files,
    }
    if data.get("scope"):
        result["members"] = [
            [
                member["id"],
                member.get("customs_approval_id") or member["review_id"],
                member["review_revision"],
                data["scopeNotices"][member["id"]]["id"],
            ]
            for member in data["scopeTasks"]
        ]
    return result


def read_files(data, root, connection=None):
    """通知附件：外贸读共享盘已归档合同；电商按当前子采购行实时生成，不落盘。"""
    orders = {row["purchase_order_id"] for row in data["lines"]}
    if data["task"]["business_line"] == "ecommerce":
        return _ecommerce_files(connection, orders, data["scopeTasks"], data["lines"])
    saved = {}
    for doc in data["documents"]:
        previous = saved.get(doc["purchase_order_id"])
        if previous and (previous["sha256"], previous["ns_environment"], previous["ns_file_id"]) != (
            doc["sha256"],
            doc["ns_environment"],
            doc["ns_file_id"],
        ):
            raise ApiError(409, "同一子采购单的归档合同来源或内容不同，请先核实")
        saved.setdefault(doc["purchase_order_id"], doc)
    documents = list(saved.values())
    if not orders or orders != {row["purchase_order_id"] for row in documents}:
        raise ApiError(409, "本任务合同不齐全，请先完成归档")
    if not root:
        raise ApiError(409, "合同共享盘路径尚未配置")
    if len(documents) > 9:
        raise ApiError(409, "本次合同超过 9 个附件，不能自动拆分发送，请使用人工流程")
    files, contents = [], []
    try:
        resolved_root = Path(root).resolve(strict=True)
        for row in documents:
            if row["status"] != "archived" or not row["archive_path"]:
                raise ApiError(409, "合同尚未全部归档")
            path = Path(row["archive_path"]).resolve(strict=True)
            if not path.is_relative_to(resolved_root) or not path.is_file():
                raise ApiError(409, "合同路径不在归档目录内或不是文件")
            if not row["filename"] or Path(row["filename"]).name != row["filename"]:
                raise ApiError(409, "合同文件名无效")
            with path.open("rb") as stream:
                content = stream.read(20 * 1024 * 1024 + 1)
            if len(content) <= 5 or len(content) > 20 * 1024 * 1024:
                raise ApiError(409, "合同必须大于 5 字节且不超过 20 MB，不能自动发送")
            if hashlib.sha256(content).hexdigest() != row["sha256"]:
                raise ApiError(409, "合同内容已变化，请核实归档文件")
            files.append({"filename": row["filename"], "sha256": row["sha256"], "size": len(content)})
            contents.append(content)
    except (OSError, RuntimeError):
        raise ApiError(409, "合同文件不存在或不可读，请检查共享盘权限") from None
    return files, contents


def _ecommerce_files(connection, orders, tasks, lines):
    """电商合同：柜号_供应商简称.xlsx，内容按当前子采购行生成；不读取共享盘、不依赖归档记录。"""
    if not orders:
        raise ApiError(409, "本任务没有子采购单，无法生成电商合同")
    if len(orders) > 9:
        raise ApiError(409, "本次合同超过 9 个附件，不能自动拆分发送，请使用人工流程")
    generated = generate_contracts(connection, orders, tasks, lines)
    if set(generated) != orders:
        raise ApiError(409, "电商子采购合同生成不完整，请刷新后核对子采购单")
    files, contents = [], []
    ids = sorted(orders)
    names = attachment_names([(generated[key]["filename"], generated[key]["order_no"]) for key in ids])
    for order_id, filename in zip(ids, names, strict=True):
        contract = generated[order_id]
        content = contract["content"]
        if len(content) <= 5 or len(content) > 20 * 1024 * 1024:
            raise ApiError(409, "电商合同必须大于 5 字节且不超过 20 MB，不能自动发送")
        files.append(
            {
                "filename": filename,
                "sha256": contract["sha256"],
                "size": len(content),
            }
        )
        contents.append(content)
    return files, contents
