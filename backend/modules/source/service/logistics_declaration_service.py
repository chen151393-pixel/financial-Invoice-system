"""只保存已完整读完的一轮物流来源；更正和消失保留历史。

只有开票字段变化才更换开票口径版本并转人工复核；其他字段变化只留存快照与历史，不影响审核和任务。
"""

import hashlib
import json
from datetime import UTC, datetime

from backend.core.errors import ApiError
from backend.integrations.logistics.contract import FINAL_PROTOCOL, LEGACY_PROTOCOL

from ..dao import logistics_declaration_dao as dao
from ..dao import logistics_declaration_source_dao
from ..policy.logistics_invoicing_policy import alternate_invoice_defaults, invoicing_fields

MISSING_REASON = "完整查询后资料未返回，可能已撤销或移出当前范围，请人工核实原开票来源"


def _digest(record):
    return hashlib.sha256(
        json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _same_invoice_defaults(record, previous_digest):
    alternate = alternate_invoice_defaults(record)
    return alternate is not None and _digest(alternate) == previous_digest


def _review(previous):
    """开票字段未变时沿用原复核标记；仅因消失产生的标记随资料返回清除。"""
    if previous["is_active"] or previous["review_reason"] != MISSING_REASON:
        return {"review_required": previous["review_required"], "review_reason": previous["review_reason"]}
    return {"review_required": False, "review_reason": None}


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
    if not event.records:
        return
    ids = [record["declarationId"] for record in event.records]
    existing = dao.page_heads(connection, event.scope, ids)
    # 同页用 ID 集合校验，跨页用上页已落库的轮次校验。重复时回滚整轮。
    if len(set(ids)) != len(ids) or any(row["last_job_id"] == event.job_id for row in existing.values()):
        raise ApiError(502, "物流分页出现重复资料 ID，本轮未保存，请重新拉取")
    legacy_review = protocol == LEGACY_PROTOCOL or (
        len(existing) < len(ids) and dao.legacy_exists(connection, event.scope, LEGACY_PROTOCOL)
    )
    digests = {record["declarationId"]: _digest(record) for record in event.records}
    snapshots = dao.saved_snapshots(
        connection,
        [row["id"] for key, row in existing.items() if row["content_sha256"] != digests[key]],
    )
    unchanged = []
    for record in event.records:
        previous = existing.get(record["declarationId"])
        if previous and previous["protocol"] != protocol:
            raise ApiError(409, "新旧协议意外返回相同资料 ID，不能覆盖旧来源，请人工核对")
        digest = digests[record["declarationId"]]
        new_version = not previous or previous["version_id"] != record["returnVersionId"]
        if not new_version and (
            previous["content_sha256"] == digest
            or (protocol == FINAL_PROTOCOL and _same_invoice_defaults(record, previous["content_sha256"]))
        ):
            if previous["is_active"]:
                unchanged.append(previous["id"])
            else:
                dao.change(
                    connection,
                    previous["id"],
                    {
                        "last_job_id": event.job_id,
                        "is_active": True,
                        **_review(previous),
                        "updated_at": now,
                    },
                )
                dao.record_check(connection, previous, event.job_id, "restored", previous["content_sha256"])
            continue
        same_basis = previous and invoicing_fields(snapshots.get(previous["id"]) or {}) == invoicing_fields(
            record
        )
        if same_basis:
            basis = {
                "basis_version_id": previous["basis_version_id"],
                "basis_sha256": previous["basis_sha256"],
                **_review(previous),
            }
        else:
            reason = None
            if previous:
                reason = "物流开票资料已更正，请人工核实原开票来源"
            elif legacy_review:
                reason = "新旧稳定身份算法不同，需人工核对旧来源及票据关联，不得直接重复开票"
            basis = {
                "basis_version_id": record["returnVersionId"],
                "basis_sha256": digest,
                "review_required": reason is not None,
                "review_reason": reason,
            }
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
            **basis,
            "last_job_id": event.job_id,
            "revision": previous["revision"] + int(new_version) if previous else 1,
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
        if new_version:
            _history(connection, head_id, values, event.job_id)
        else:
            kind = "refreshed" if previous["is_active"] else "restored"
            dao.record_check(connection, previous, event.job_id, kind, digest)
    # 仅更新本轮出现标记，否则完整轮次会将未变资料误判为消失。
    dao.mark_seen(connection, unchanged, event.job_id)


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
        values = {"is_active": False, "updated_at": datetime.now(UTC).replace(tzinfo=None)}
        if not previous["review_required"]:
            # 已有更正待核实的原因不被消失覆盖，资料返回后仍须处理。
            values.update(review_required=True, review_reason=MISSING_REASON)
        dao.change(connection, previous["id"], values)
        dao.record_check(connection, previous, event.job_id, "missing", previous["content_sha256"])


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
            head, history, checks = dao.detail(connection, self.scope, head_id)
        if not head:
            raise ApiError(404, "物流来源资料不存在")
        return {
            "declaration": dict(head),
            "history": [dict(row) for row in history],
            "checks": [
                {
                    "id": row["id"],
                    "kind": row["kind"],
                    "version_id": row["version_id"],
                    "job_id": row["job_id"],
                    "created_at": row["created_at"].isoformat() + "Z",
                }
                for row in checks
            ],
        }
