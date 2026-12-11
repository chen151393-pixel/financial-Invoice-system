"""只保存已完整读完的一轮物流来源；更正和消失保留历史并转人工复核。"""

import hashlib
import json
from datetime import UTC, datetime

from backend.core.errors import ApiError
from backend.integrations.logistics.contract import FINAL_PROTOCOL, LEGACY_PROTOCOL

from ..dao import logistics_declaration_dao as dao
from ..dao import logistics_declaration_source_dao


def _history(connection, head_id, values, job_id):
    dao.version(
        connection,
        {
            "declaration_id": head_id,
            "protocol": values["protocol"],
            "revision": values["revision"],
            "version_id": values["version_id"],
            "is_active": values["is_active"],
            "snapshot": values["snapshot"],
            "job_id": job_id,
        },
    )


def on_logistics_declarations_fetched(connection, event):
    now = datetime.now(UTC).replace(tzinfo=None)
    protocol = getattr(event, "protocol", LEGACY_PROTOCOL)
    if protocol not in (FINAL_PROTOCOL, LEGACY_PROTOCOL):
        raise ApiError(409, "不支持的物流来源协议，未保存来源")
    legacy_review = protocol == LEGACY_PROTOCOL or dao.legacy_exists(connection, event.scope, LEGACY_PROTOCOL)
    for record in event.records:
        previous = dao.get(connection, event.scope, record["declarationId"])
        if previous and previous["protocol"] != protocol:
            raise ApiError(409, "新旧协议意外返回相同资料 ID，不能覆盖旧来源，请人工核对")
        if previous and previous["last_job_id"] == event.job_id:
            # 查询期间分组变化可能使同一资料跨页重现；整轮放弃，不能猜测哪份有效。
            raise ApiError(502, "物流分页出现重复资料 ID，本轮未保存，请重新拉取")
        digest = hashlib.sha256(
            json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        changed = previous and (
            previous["version_id"] != record["returnVersionId"]
            or previous["content_sha256"] != digest
            or not previous["is_active"]
        )
        values = {
            "scope_key": event.scope,
            "protocol": protocol,
            "external_id": record["declarationId"],
            "version_id": record["returnVersionId"],
            "content_sha256": digest,
            "container_no": record["containerNo"],
            "declaration_no": record["declarationNo"],
            "customs_title": record["customsTitle"],
            "is_active": True,
            "review_required": bool(changed)
            or bool(previous and previous["review_required"])
            or bool(not previous and legacy_review),
            "review_reason": "物流资料已更正或恢复，请人工核实原开票来源"
            if changed
            else (
                previous["review_reason"]
                if previous
                else (
                    "新旧稳定身份算法不同，需人工核对旧来源及票据关联，不得直接重复开票"
                    if legacy_review
                    else None
                )
            ),
            "last_job_id": event.job_id,
            "revision": previous["revision"] + int(bool(changed)) if previous else 1,
            "snapshot": record,
            "updated_at": now,
        }
        if previous:
            head_id = previous["id"]
            dao.change(connection, head_id, values)
        else:
            head_id = dao.create(connection, values)
        logistics_declaration_source_dao.replace(
            connection,
            head_id,
            values["version_id"],
            record.get("rows") or [],
            now,
        )
        if not previous or changed:
            _history(connection, head_id, values, event.job_id)


def on_logistics_snapshot_completed(connection, event):
    if event.protocol != FINAL_PROTOCOL:
        return
    for previous in dao.missing(
        connection,
        event.scope,
        event.job_id,
        event.container_no,
        event.protocol,
        event.start_date,
        event.end_date,
    ):
        values = {
            "is_active": False,
            "review_required": True,
            "review_reason": "完整查询后资料未返回，可能已撤销或移出当前范围，请人工核实原开票来源",
            "revision": previous["revision"] + 1,
            "updated_at": datetime.now(UTC).replace(tzinfo=None),
        }
        dao.change(connection, previous["id"], values)
        _history(connection, previous["id"], {**previous, **values}, event.job_id)


class LogisticsDeclarationService:
    def __init__(self, engine, scope, require_admin):
        self.engine, self.scope, self.require_admin = engine, scope, require_admin

    def list(self, owner, container_no, page, size):
        self.require_admin(owner)
        with self.engine.connect() as connection:
            rows, total = dao.listing(connection, self.scope, container_no, page, size)
        return {
            "items": [dict(row) for row in rows],
            "total": total,
            "page": page,
            "pageSize": size,
            "pages": max(1, (total + size - 1) // size),
        }

    def detail(self, owner, head_id):
        self.require_admin(owner)
        with self.engine.connect() as connection:
            head, history = dao.detail(connection, self.scope, head_id)
        if not head:
            raise ApiError(404, "物流来源资料不存在")
        return {"declaration": dict(head), "history": [dict(row) for row in history]}
