"""回签合同批量上传：按文件名识别子采购单号，保存到所属报关单的共享盘文件夹，数据库只记录路径与校验值。

- 回签合同不阻塞通知与收票，只是任务完结的必备资料（2026-10-23 业务确认）；
- 识别不了或匹配多个单号时逐个返回原因，可指定单号后重新上传，不猜测归属；
- 同一子采购单只保留一份有效登记；撤销后重新上传另存，原件不覆盖；
- 顺序：事务外写共享盘 → 短事务登记并重算含该子采购单任务的完结状态。
"""

import base64
import binascii
import hashlib
import re
from datetime import datetime, timezone
from pathlib import PurePath

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.names import supplier_filename_name
from backend.core.write_lock import transaction
from backend.integrations.contract_archive import document_filename, ecommerce_signed_filename

from ..dao import signed_contract_dao, task_dao
from ..policy.signed_upload_policy import MAX_FILE_BYTES
from ..vo.signed_contract_vo import SignedUploadItem, SignedUploadResult
from .ecommerce_archive_reader import ecommerce_archive_heads
from .progress_service import refresh_tasks
from .upload_scope_reader import STALE, upload_targets

MAX_BYTES = 10 * 1024 * 1024
# 单号后紧跟数字或「-数字」可能是尚未同步的更长单号，不猜测；只放行 -YYYYMMDD 日期后缀。
LONGER_NUMBER = r"(?![0-9]|-(?!20[0-9]{6}(?![0-9]))[0-9])"
SIGNATURES = ((b"%PDF-", ".pdf"), (b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"))


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _extension(content):
    return next((extension for signature, extension in SIGNATURES if content.startswith(signature)), None)


class SignedContractService:
    def __init__(self, engine, directory, archive, *, logistics_scope=""):
        self.logistics_scope = logistics_scope
        self.engine, self.directory, self.archive = engine, directory, archive

    def upload(self, body, actor, *, line=None):
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能上传回签合同")
        if self.archive is None or not self.archive.configured(line):
            raise ApiError(503, "合同共享盘路径尚未配置，回签合同未保存")
        if body.taskScope:
            with self.engine.connect() as connection:
                line = upload_targets(connection, body.taskScope, line).line
        return SignedUploadResult(items=[self._one(item, actor, line, body.taskScope) for item in body.files])

    def _one(self, item, actor, line, scope):
        result = {"filename": item.filename, "orderNumber": item.orderNo}
        try:
            content = base64.b64decode(item.content, validate=True)
        except (ValueError, binascii.Error):
            return SignedUploadItem(**result, status="failed", reason="文件内容无法读取，请重新选择文件")
        try:
            return self.process_content(
                item.filename,
                content,
                item.orderNo,
                actor,
                max_bytes=MAX_BYTES,
                line=line,
                queued_scope=scope,
            )
        except ApiError as error:
            # 单个文件的范围或版本冲突不能掩盖同批已保存的结果。
            if error.status != 409:
                raise
            return SignedUploadItem(**result, status="failed", reason=error.message)

    def process_content(
        self, filename, content, order_no, actor, *, max_bytes=MAX_FILE_BYTES, line=None, queued_scope=None
    ):
        """后台队列与旧上传入口共用同一匹配、归档和完结规则。"""
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能上传回签合同")
        if self.archive is None or not self.archive.configured(line):
            raise ApiError(503, "合同共享盘路径尚未配置，回签合同未保存")
        result = {"filename": filename, "orderNumber": order_no}
        extension = _extension(content)
        if extension is None:
            return SignedUploadItem(**result, status="failed", reason="仅支持 PDF、JPG、PNG 格式的回签合同")
        if len(content) > max_bytes:
            return SignedUploadItem(
                **result, status="failed", reason=f"单个文件不能超过 {max_bytes // 1024 // 1024} MB"
            )
        targets = None
        if queued_scope:
            with self.engine.connect() as connection:
                targets = upload_targets(connection, queued_scope, line, queued=True)
            line = targets.line
        options = {"order_ids": sorted(targets.orders)} if targets else {}
        stem = PurePath(filename).stem
        orders = (
            self.directory.orders_by_number(order_no, **options)
            if order_no
            else self._match_scoped(stem, targets)
            if targets
            else self._match(stem)
        )
        if line:
            orders = [row for row in orders if row.get("business_line") == line]
        if not orders and not order_no and line in (None, "ecommerce") and self.archive.ecommerce_root:
            orders = self._match_container(stem, **options)
        if targets:
            orders = [row for row in orders if targets.contains(row["id"], row)]
            if not orders:
                return SignedUploadItem(
                    **result,
                    status="unmatched",
                    reason="当前任务范围内未匹配到有效子采购单，请核对文件或指定单号",
                )
        if not orders:
            reason = (
                "未找到该子采购单号，请核对后重试"
                if order_no
                else "未能从文件名识别子采购单号，请指定单号后重新上传"
            )
            return SignedUploadItem(**result, status="unmatched", reason=reason)
        if len(orders) > 1:
            numbers = "、".join(sorted(order["order_no"] for order in orders))
            return SignedUploadItem(
                **result, status="ambiguous", reason=f"文件名匹配到多个子采购单：{numbers}，请指定单号"
            )
        order = orders[0]
        result["orderNumber"] = order["order_no"]
        if order.get("business_line") != "ecommerce" and order["customs_declaration_id"] is None:
            return SignedUploadItem(
                **result, status="unmatched", reason="该子采购单尚未关联报关单，无法确定归档文件夹"
            )
        return self._save(order, content, extension, filename, actor, result, queued_scope)

    def _match_container(self, stem, **options):
        # 只识别通知附件的“柜号_供应商”格式，不按相近名称猜测。
        container, _, name = stem.partition("_")
        if not container or not name:
            return []
        rows = self.directory.ecommerce_container_orders(container, **options)
        return [
            row
            for row in rows
            if name in (row["supplier_name"], supplier_filename_name(row["supplier_name"]))
        ]

    def _match_scoped(self, stem, targets):
        """范围内的单号须独立出现；先用全部有效单号排除范围外的更长单号，再核对后缀。"""
        found = self.directory.orders_in_text(stem)
        numbers = sorted({row["order_no"] for row in found}, key=len, reverse=True)

        def standalone(number):
            text = stem
            for other in numbers:
                if other != number and number in other:
                    text = text.replace(other, "\0")
            return re.search(r"(?<![A-Za-z0-9])" + re.escape(number) + LONGER_NUMBER, text)

        return [row for row in found if targets.contains(row["id"], row) and standalone(row["order_no"])]

    def _match(self, stem):
        """文件名中出现的子采购单号；一个单号包含另一个时取较长者（如 X-1 与 X-10）。"""
        found = self.directory.orders_in_text(stem)
        return [
            order
            for order in found
            if not any(
                other["order_no"] != order["order_no"] and order["order_no"] in other["order_no"]
                for other in found
            )
        ]

    def _save(self, order, content, extension, original, actor, result, scope):
        digest = hashlib.sha256(content).hexdigest()
        try:
            with self.engine.connect() as connection:
                previous = signed_contract_dao.latest(connection, order["id"])
        except SQLAlchemyError:
            raise ApiError(503, "回签合同记录读取失败，请检查业务数据库") from None
        if previous and previous["active"]:
            return self._existing(previous, digest, result)
        # 按上次撤销的登记编号区分版本，同一轮重试仍能校验同一路径。
        if previous:
            extension = f"_重传{previous['id']}{extension}"
        ecommerce = order.get("business_line") == "ecommerce"
        try:
            if ecommerce:
                with self.engine.connect() as connection:
                    head = ecommerce_archive_heads(
                        connection,
                        {order["id"]: order["logistics_declaration_id"]},
                        logistics_scope=self.logistics_scope,
                    )[order["id"]]
                filename = ecommerce_signed_filename(head, order, extension)
                path, name = self.archive.save_ecommerce(head, filename, content)
            else:
                head = self.directory.declarations([order["customs_declaration_id"]]).get(
                    order["customs_declaration_id"]
                )
                if head is None:
                    return SignedUploadItem(
                        **result, status="unmatched", reason="所属报关单不存在，无法确定归档文件夹"
                    )
                filename = document_filename("回签合同", order["order_no"], extension=extension)
                path, name = self.archive.save_file(head, filename, content)
        except SQLAlchemyError:
            raise ApiError(503, "电商回签合同来源读取失败，请检查业务数据库") from None
        except ApiError as error:
            return SignedUploadItem(**result, status="failed", reason=error.message)
        try:
            with transaction(self.engine, "task") as connection:
                if scope:
                    current = upload_targets(
                        connection, scope, order["business_line"], queued=True, lock=True
                    )
                    if not current.contains(order["id"], order):
                        raise ApiError(409, STALE)
                existing = signed_contract_dao.latest(connection, order["id"], lock=True)
                if existing and existing["active"]:
                    return self._existing(existing, digest, result)
                if existing != previous:
                    raise ApiError(409, "归档期间回签版本已变化，请刷新后核实")
                now = _now()
                signed_contract_dao.insert_contract(
                    connection,
                    {
                        "purchase_order_id": order["id"],
                        "customs_declaration_id": None if ecommerce else order["customs_declaration_id"],
                        "logistics_declaration_id": order["logistics_declaration_id"] if ecommerce else None,
                        "order_no": order["order_no"],
                        "original_filename": original[:255],
                        "filename": name,
                        "sha256": digest,
                        "archive_path": path,
                        "uploaded_by": actor,
                    },
                    now,
                )
                refresh_tasks(
                    connection,
                    task_dao.current_ids_by_orders(connection, [order["id"]]),
                    actor,
                    "回签合同已上传",
                    now,
                )
        except IntegrityError:
            return SignedUploadItem(
                **result, status="conflict", reason="该子采购单的回签合同正在被同时上传，请刷新后核对"
            )
        except SQLAlchemyError:
            raise ApiError(
                503, "文件已保存到共享盘，但记录保存失败；请重新上传，同内容文件不会重复覆盖"
            ) from None
        return SignedUploadItem(**result, status="saved", reason="已保存到共享盘", archivePath=path)

    @staticmethod
    def _existing(existing, digest, result):
        if existing["sha256"] == digest:
            return SignedUploadItem(
                **result, status="saved", reason="已上传过相同文件", archivePath=existing["archive_path"]
            )
        return SignedUploadItem(
            **result,
            status="conflict",
            reason="该子采购单已上传过不同的回签合同，未覆盖；如需更换，请先在未完结的任务详情中撤销上传，再重新上传",
            archivePath=existing["archive_path"],
        )
