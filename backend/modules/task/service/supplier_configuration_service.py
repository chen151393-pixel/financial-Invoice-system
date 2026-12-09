"""统一保存通知、企微群与按抬头的分工；外部核实在事务外，落库整体提交。"""

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import supplier_company_config_dao as company_dao
from ..dao import supplier_setting_dao
from ..dto.supplier_owner_dto import OwnerChange
from ..mapper.supplier_group_mapper import binding, notify
from ..policy.supplier_assignment_policy import assigned_suppliers
from ..vo.supplier_configuration_vo import ConfigurationDetail, ConfigurationPreview, ConfigurationSaved
from ..vo.supplier_group_vo import SupplierProfile
from ..vo.supplier_owner_vo import OwnerItem
from . import supplier_company_reader as company_reader
from . import supplier_owner_reader as reader
from .group_binding_writer import write_binding
from .supplier_group_service import SupplierGroupService
from .supplier_owner_service import apply_owner_change, impact


def linked_notification(body):
    """通知是唯一启停入口：有群且开启通知才启用绑定，不信任旧客户端的独立群开关。"""
    return body.model_copy(update={"groupEnabled": body.notifyEnabled and body.chatId is not None})


class SupplierConfigurationService:
    def __init__(self, engine, groups):
        self.engine, self.groups = engine, groups

    def _current(self, connection, supplier_id, business_line, company_id=None, *, lock=False):
        directory, _ = reader.choices(connection, business_line)
        supplier = next(
            (row for row in directory["suppliers"] if row["id"] == supplier_id and row["is_active"]), None
        )
        if supplier is None:
            raise ApiError(404, "供应商不存在、已停用或不属于当前业务线")
        if company_id is not None:
            company = next(
                (row for row in directory["companies"] if row["id"] == company_id and row["is_active"]), None
            )
            if company is None or (
                business_line == "trade" and company["ns_account"] != supplier["ns_account"]
            ):
                raise ApiError(400, "采购抬头须有效且属于当前供应商账套")
        state = company_reader.state(connection, supplier_id, company_id, lock=lock)
        group, setting = state["binding"], state["setting"]
        return supplier, group, setting

    def detail(self, supplier_id, business_line, actor, company_id=None):
        try:
            with self.engine.connect() as connection, connection.begin():
                supplier, group, setting = self._current(connection, supplier_id, business_line, company_id)
                owners = reader.for_suppliers(connection, business_line, [supplier_id])
                options = reader.options(connection, business_line)
                if business_line == "trade":
                    options.companies = [
                        row for row in options.companies if row.account == supplier["ns_account"]
                    ]
                company_name = next((row.name for row in options.companies if row.id == company_id), "")
                if company_id is not None:
                    owners = [row for row in owners if row.companyId == company_id]
                    if not owners:
                        owners = [
                            OwnerItem(
                                supplierId=supplier_id,
                                supplierName=supplier["name"],
                                nsInternalId=supplier["ns_internal_id"] or "",
                                account=supplier["ns_account"] or "",
                                businessLine=business_line,
                                companyId=company_id,
                                companyName=company_name,
                                revision=0,
                                groupBound=group is not None,
                                status="unassigned",
                            )
                        ]
                state = company_reader.state(connection, supplier_id, company_id)
                return ConfigurationDetail(
                    companyId=company_id,
                    companyName=company_name,
                    companyRevision=state["companyRevision"],
                    inheritedRevision=state["inheritedRevision"],
                    inherited=state["inherited"],
                    profile=SupplierProfile(
                        supplierId=str(supplier_id),
                        supplierName=supplier["name"],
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
            _, current, _ = self._current(connection, body.supplierId, body.businessLine, body.companyId)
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
            connection, body.supplierId, body.businessLine, body.companyId, lock=lock
        )
        if body.companyId is not None:
            state = company_reader.state(connection, body.supplierId, body.companyId, lock=lock)
            if (
                body.companyRevision != state["companyRevision"]
                or body.inheritedRevision != state["inheritedRevision"]
            ):
                raise ApiError(409, "当前抬头或继承的默认配置已变化，请重新读取")
        if body.notifyRevision != (setting["version"] if setting else 0):
            raise ApiError(409, "通知设置已变化，请重新读取配置")
        if body.groupRevision != (group["version"] if group else 0):
            raise ApiError(409, "开票群配置已变化，请重新读取配置")
        companies = {row.id: row.name for row in reader.options(connection, body.businessLine).companies}
        plans, changes, tokens = [], [], []
        for row in sorted(body.ownerChanges, key=lambda item: item.companyId):
            change = OwnerChange(
                businessLine=body.businessLine,
                items=[{"supplierId": body.supplierId, "companyId": row.companyId, "revision": row.revision}],
                memberId=row.memberId,
                effectiveDate=row.effectiveDate,
                reason=row.reason,
                transferOpenTasks=False,
            )
            member, preview = impact(connection, change)
            plans.append((change, member))
            changes.append(
                {
                    "companyName": companies[row.companyId],
                    "memberName": member["name"],
                    "effectiveDate": preview.effectiveDate,
                }
            )
            tokens.append(preview.previewToken)
        payload = {
            "body": body.model_dump(mode="json", exclude={"previewToken"}),
            "actor": actor,
            "group": fields,
            "owners": tokens,
        }
        token = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        reason = (
            "当前采购抬头的通知、群与人员一并保存；不会覆盖其他抬头，不会发送消息或交接已有任务。"
            if body.companyId is not None
            else "三项配置一并保存；不会发送消息，也不会交接已有任务。"
        )
        if body.notifyEnabled and not body.chatId:
            reason += "通知偏好已开启，尚未绑定企微群，绑定后才能办理群通知。"
        if body.businessLine == "ecommerce":
            reason += "电商后续开票流程尚未接入。"
        elif not body.notifyEnabled:
            reason += (
                "外贸后续审核不再生成该供应商当前抬头的新开票任务，已有任务保留。"
                if body.companyId is not None
                else "外贸后续审核不再生成该供应商的新开票任务，已有任务保留。"
            )
        return plans, ConfigurationPreview(
            previewToken=token,
            supplierName=supplier["name"],
            companyName=companies.get(body.companyId, ""),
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
                if body.companyId is not None:
                    values = {
                        key: fields[key] if fields else None
                        for key in ("chat_id", "group_name", "owner_name", "owner_userid")
                    }
                    if not company_dao.save(
                        connection,
                        body.supplierId,
                        body.companyId,
                        body.companyRevision,
                        {**values, "notify_enabled": body.notifyEnabled},
                        actor,
                        now,
                    ):
                        raise ApiError(409, "当前抬头配置已变化，请重新读取")
                elif setting is None:
                    supplier_setting_dao.insert_setting(
                        connection, body.supplierId, body.notifyEnabled, actor, now
                    )
                elif setting[
                    "notify_enabled"
                ] != body.notifyEnabled and not supplier_setting_dao.update_setting(
                    connection, body.supplierId, body.notifyEnabled, body.notifyRevision, actor, now
                ):
                    raise ApiError(409, "通知设置已变化，请重新预览")
                if fields and body.companyId is None:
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
                    message=(
                        f"{preview.companyName}的通知、开票群和人员分工已保存；其他抬头未改动，未发送消息。"
                        if body.companyId is not None
                        else "供应商通知、企微群和人员分工已统一保存；未发送消息，已有任务归属不变。"
                    ),
                )
        except IntegrityError:
            raise ApiError(409, "配置已被其他操作修改，请重新读取后预览") from None
        except SQLAlchemyError:
            raise ApiError(503, "配置保存结果暂时无法确认，请重新读取核实，勿直接重复提交") from None
