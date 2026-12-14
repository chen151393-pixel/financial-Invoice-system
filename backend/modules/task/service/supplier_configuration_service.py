"""统一保存通知、企微群与供应商级负责人；外部核实在事务外，落库整体提交。"""

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import supplier_setting_dao
from ..dto.supplier_owner_dto import OwnerChange
from ..mapper.supplier_group_mapper import binding, notify
from ..policy.supplier_assignment_policy import assigned_suppliers
from ..vo.supplier_configuration_vo import ConfigurationDetail, ConfigurationPreview, ConfigurationSaved
from ..vo.supplier_group_vo import SupplierProfile
from . import supplier_owner_reader as reader
from . import supplier_scope_reader as scope
from .group_binding_writer import write_binding
from .supplier_group_service import SupplierGroupService
from .supplier_owner_service import apply_owner_change, impact


def linked_notification(body):
    """通知是唯一启停入口：有群且开启通知才启用绑定，不信任旧客户端的独立群开关。"""
    return body.model_copy(update={"groupEnabled": body.notifyEnabled and body.chatId is not None})


class SupplierConfigurationService:
    def __init__(self, engine, groups):
        self.engine, self.groups = engine, groups

    def _current(self, connection, supplier_id, business_line, *, lock=False):
        directory, _ = reader.choices(connection, business_line)
        supplier = next(
            (row for row in directory["suppliers"] if row["id"] == supplier_id and row["is_active"]), None
        )
        if supplier is None:
            raise ApiError(404, "供应商不存在、已停用或不属于当前业务线")
        state = scope.state(connection, supplier_id, lock=lock)
        group, setting = state["binding"], state["setting"]
        return supplier, group, setting

    def detail(self, supplier_id, business_line, actor):
        try:
            with self.engine.connect() as connection, connection.begin():
                supplier, group, setting = self._current(connection, supplier_id, business_line)
                owners = reader.for_suppliers(connection, business_line, [supplier_id])
                options = reader.options(connection, business_line)
                return ConfigurationDetail(
                    profile=SupplierProfile(
                        supplierId=str(supplier_id),
                        supplierName=supplier.get("display_name") or supplier["name"],
                        businessLine=business_line,
                        account=supplier["ns_account"] or "",
                        nsInternalId=supplier["ns_internal_id"] or "",
                        masterRevision=supplier["revision"],
                        binding=binding(group, supplier) if group else None,
                        notify=notify(setting),
                        owners=owners,
                        ownerStatus="assigned" if supplier_id in assigned_suppliers(owners) else "unassigned",
                    ),
                    owners=owners,
                    options=options,
                    manage=SupplierGroupService.capability(actor),
                )
        except SQLAlchemyError:
            raise ApiError(503, "供应商配置读取失败，请刷新后重试") from None

    def _group_fields(self, body, actor):
        if not SupplierGroupService.capability(actor).allowed:
            raise ApiError(403, "服务身份只读，不能维护供应商配置")
        with self.engine.connect() as connection:
            _, current, _ = self._current(connection, body.supplierId, body.businessLine)
        if body.groupRevision != (current["version"] if current else 0):
            raise ApiError(409, "开票群配置已变化，请重新读取配置")
        if not body.chatId:
            if current:
                raise ApiError(400, "已有群绑定请使用停用，不能直接删除群身份")
            return None
        if current and not body.groupEnabled and body.chatId == current["chat_id"]:
            return {key: current[key] for key in ("group_name", "chat_id", "owner_name", "owner_userid")}
        # 真实群和群主核实在所有写入事务之外，预览或保存都不发送消息。
        return self.groups._live_group(body.chatId)

    def _inspect(self, connection, body, actor, fields, *, lock=False):
        supplier, group, setting = self._current(
            connection, body.supplierId, body.businessLine, lock=lock
        )
        if body.notifyRevision != (setting["version"] if setting else 0):
            raise ApiError(409, "通知设置已变化，请重新读取配置")
        if body.groupRevision != (group["version"] if group else 0):
            raise ApiError(409, "开票群配置已变化，请重新读取配置")
        plans, changes, tokens = [], [], []
        for row in body.ownerChanges:
            change = OwnerChange(
                businessLine=body.businessLine,
                items=[{"supplierId": body.supplierId, "revision": row.revision}],
                memberId=row.memberId,
                effectiveDate=row.effectiveDate,
                reason=row.reason,
                transferOpenTasks=False,
            )
            member, preview = impact(connection, change)
            plans.append((change, member))
            changes.append({"memberName": member["name"], "effectiveDate": preview.effectiveDate})
            tokens.append(preview.previewToken)
        payload = {
            "body": body.model_dump(mode="json", exclude={"previewToken"}),
            "actor": actor,
            "group": fields,
            "owners": tokens,
        }
        token = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        reason = "三项配置一并保存；不会发送消息，也不会交接已有任务。"
        if body.notifyEnabled and not body.chatId:
            reason += "通知偏好已开启，尚未绑定企微群，绑定后才能办理群通知。"
        if body.businessLine == "ecommerce":
            reason += "电商后续开票流程尚未接入。"
        elif not body.notifyEnabled:
            reason += "外贸后续审核不再生成该供应商的新开票任务，已有任务保留。"
        return plans, ConfigurationPreview(
            previewToken=token,
            supplierName=supplier["name"],
            businessLine=body.businessLine,
            notifyEnabled=body.notifyEnabled,
            groupName=fields["group_name"] if fields else "未绑定",
            groupEnabled=body.groupEnabled,
            ownerChanges=changes,
            reason=reason,
        )

    def preview(self, body, actor):
        body = linked_notification(body)
        try:
            fields = self._group_fields(body, actor)
            with self.engine.connect() as connection, connection.begin():
                return self._inspect(connection, body, actor, fields)[1]
        except SQLAlchemyError:
            raise ApiError(503, "配置预览失败，请刷新后重试") from None

    def save(self, body, actor):
        body = linked_notification(body)
        try:
            fields = self._group_fields(body, actor)
            with transaction(self.engine) as connection:
                plans, preview = self._inspect(connection, body, actor, fields, lock=True)
                if preview.previewToken != body.previewToken:
                    raise ApiError(409, "预览后配置、人员或企微群信息已变化，请重新预览")
                now = datetime.now(UTC).replace(tzinfo=None)
                setting = supplier_setting_dao.get(connection, body.supplierId)
                if setting is None:
                    supplier_setting_dao.insert_setting(
                        connection, body.supplierId, body.notifyEnabled, actor, now
                    )
                elif setting[
                    "notify_enabled"
                ] != body.notifyEnabled and not supplier_setting_dao.update_setting(
                    connection, body.supplierId, body.notifyEnabled, body.notifyRevision, actor, now
                ):
                    raise ApiError(409, "通知设置已变化，请重新预览")
                if fields:
                    write_binding(
                        connection,
                        body.supplierId,
                        body.groupRevision,
                        fields,
                        actor,
                        now,
                        enabled=body.groupEnabled,
                    )
                for change, member in plans:
                    apply_owner_change(connection, change, member, actor, now)
                return ConfigurationSaved(
                    supplierId=body.supplierId,
                    savedOwners=len(plans),
                    message="供应商通知、企微群和人员分工已统一保存；未发送消息，已有任务归属不变。",
                )
        except IntegrityError:
            raise ApiError(409, "配置已被其他操作修改，请重新读取后预览") from None
        except SQLAlchemyError:
            raise ApiError(503, "配置保存结果暂时无法确认，请重新读取核实，勿直接重复提交") from None
