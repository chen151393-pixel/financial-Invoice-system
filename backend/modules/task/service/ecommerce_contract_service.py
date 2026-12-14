"""只读办理范围内的电商合同，整组下载时任何成员失效均中止。"""

import re
from collections import defaultdict
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.modules.source.public import ecommerce_contract_preview

from ..dao import supplier_task_dao, task_dao, task_line_dao
from ..policy.notification_policy import attachment_names
from ..vo.ecommerce_contract_vo import ContractPreview
from .basis_guard import CHANGED, changed_task_ids
from .ecommerce_contract_context_reader import generate_contracts
from .supplier_task_service import revision
from .task_service import READ_ERROR


def _filename(value):
    return re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", value).lstrip(" .") or "子采购合同.xlsx"


def _orders(connection, task_id, scope):
    task = task_dao.get(connection, task_id)
    if not task:
        raise ApiError(404, "开票任务不存在")
    if task["business_line"] != "ecommerce" or task["status"] == "superseded":
        raise ApiError(409, "仅可查看有效电商任务的合同")
    rows = [task]
    if scope.grouped:
        rows = supplier_task_dao.by_anchor(connection, task_id, completed=scope.completed)
        if not any(row["id"] == task_id for row in rows) or not scope.scopeRevision:
            raise ApiError(409, "供应商任务范围已变化，请刷新详情")
    ids = {row["id"] for row in rows}
    lines = task_line_dao.by_tasks(connection, sorted(ids))
    if scope.grouped and revision(connection, rows, lines=lines) != scope.scopeRevision:
        raise ApiError(409, "供应商任务范围已变化，请刷新详情")
    if {line["task_id"] for line in lines} != ids or changed_task_ids(connection, lines):
        raise ApiError(409, CHANGED)
    orders = defaultdict(set)
    for line in lines:
        orders[line["purchase_order_id"]].add(line["purchase_line_id"])
    return rows, lines, orders


class EcommerceContractService:
    def __init__(self, engine):
        self.engine = engine

    def _files(self, task_id, scope, order_id=None):
        try:
            with self.engine.connect() as connection:
                tasks, lines, orders = _orders(connection, task_id, scope)
                if order_id is not None and order_id not in orders:
                    raise ApiError(404, "当前任务范围内找不到该子采购单")
                selected = [order_id] if order_id is not None else sorted(orders)
                return generate_contracts(connection, selected, tasks, lines)
        except SQLAlchemyError:
            raise ApiError(503, READ_ERROR) from None

    def preview(self, task_id, order_id, scope):
        file = self._files(task_id, scope, order_id)[order_id]
        return ContractPreview(
            filename=_filename(file["filename"]),
            sha256=file["sha256"],
            hasStamp=file["has_stamp"],
            rows=ecommerce_contract_preview(file["content"]),
        )

    def download(self, task_id, order_id, body):
        file = self._files(task_id, body, order_id)[order_id]
        if body.previewSha256 and file["sha256"] != body.previewSha256:
            raise ApiError(409, "合同内容已变化，请关闭并重新预览")
        return _filename(file["filename"]), file["content"]

    def archive(self, task_id, scope):
        files = list(self._files(task_id, scope).values())
        names = attachment_names([(_filename(f["filename"]), f["order_no"]) for f in files])
        buffer = BytesIO()
        used = set()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            for name, file in zip(names, files, strict=True):
                name = _filename(name)
                if name.casefold() in used:
                    name = f"{file['sha256'][:12]}_{name}"
                if name.casefold() in used:
                    raise ApiError(409, "合同文件名重复，请逐份下载")
                used.add(name.casefold())
                archive.writestr(name, file["content"])
        return _filename(f"{files[0]['supplier']}_子采购合同.zip"), buffer.getvalue()
