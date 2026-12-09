"""供应商档案：来源门面分页读取真实供应商，叠加本模块群绑定与"是否开启供应商通知"设置。"""

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.search_terms import search_terms
from backend.core.write_lock import transaction

from ..dao import supplier_group_dao, supplier_setting_dao
from ..mapper.supplier_group_mapper import binding, notify
from ..policy.supplier_assignment_policy import assigned_suppliers
from ..vo.capability import Capability
from ..vo.supplier_group_vo import SupplierNotify, SupplierProfileList
from . import supplier_owner_reader
from . import supplier_procurement_reader as procurement
from .supplier_group_service import SupplierGroupService

CONFLICT = "供应商通知设置已被他人修改，请刷新后重试"


class SupplierProfileService:
    def __init__(self, engine, directory):
        self.engine, self.directory = engine, directory

    def browse(self, query, actor):
        try:
            with self.engine.connect() as connection:
                lines = ("trade", "ecommerce") if query.businessLine == "all" else (query.businessLine,)
                owner_rows = [
                    item
                    for line in lines
                    for item in supplier_owner_reader.for_suppliers(connection, line, None)
                ]
                assigned = assigned_suppliers(owner_rows)
                owner_map = {}
                company_map = {}
                for item in owner_rows:
                    owner_map.setdefault(item.supplierId, []).append(item)
                    if not query.account or item.account == query.account:
                        company_map[item.companyId] = {
                            "id": item.companyId,
                            "name": item.companyName,
                            "account": item.account,
                        }
                index = procurement.load(connection, owner_rows)
                included = (
                    procurement.matching(
                        index,
                        enabled=query.status == "enabled"
                        if query.status in ("enabled", "disabled")
                        else None,
                        group_names=search_terms(query.groupName),
                        owners=search_terms(query.owner),
                    )
                    if query.status in ("bound", "enabled", "disabled") or query.groupName or query.owner
                    else None
                )
                if query.status == "bound":
                    included = set(included) & index["bound"]
                excluded = index["bound"] if query.status == "unbound" else []
                if query.status == "notify_off":
                    notify_off = index["muted"]
                    included = notify_off if included is None else sorted(set(included) & set(notify_off))
                if query.status == "assigned":
                    included = sorted(assigned) if included is None else sorted(set(included) & assigned)
                elif query.status == "unassigned":
                    excluded = sorted(set(excluded) | assigned)
                matched = procurement.matching(index, keyword=query.keyword) if query.keyword else []
            found = self.directory.suppliers(
                query.account,
                query.keyword,
                query.page,
                query.pageSize,
                include_ids=included,
                exclude_ids=excluded,
                matching_ids=matched,
                name_terms=search_terms(query.supplierName),
                business_line=query.businessLine,
            )
            with self.engine.connect() as connection:
                ids = [row["id"] for row in found["items"]]
                bindings = supplier_group_dao.by_suppliers(connection, ids)
                settings = supplier_setting_dao.by_suppliers(connection, ids)
            counts = self._counts(query.account, query.businessLine, assigned, index)
        except SQLAlchemyError:
            raise ApiError(503, "供应商档案读取失败，请检查业务数据库") from None
        manage = SupplierGroupService.capability(actor)
        return SupplierProfileList(
            ownerCompanies=sorted(company_map.values(), key=lambda item: (item["name"], item["id"])),
            items=[
                {
                    "supplierId": str(row["id"]),
                    "supplierName": row["name"],
                    "account": row["ns_account"] or "",
                    "businessLine": row["business_line"],
                    "masterRevision": row["revision"],
                    "nsInternalId": row["ns_internal_id"] or "",
                    "binding": binding(bindings[row["id"]], row) if row["id"] in bindings else None,
                    "notify": notify(settings.get(row["id"])),
                    "owners": owner_map.get(row["id"], []),
                    "procurements": procurement.procurements(index, row),
                    "ownerStatus": "assigned" if row["id"] in assigned else "unassigned",
                }
                for row in found["items"]
            ],
            total=found["total"],
            page=query.page,
            pageSize=query.pageSize,
            pages=max(1, (found["total"] + query.pageSize - 1) // query.pageSize),
            manage=manage,
            bulkOwners=Capability(
                allowed=manage.allowed and query.businessLine != "all",
                reason="批量更换负责人请先选择外贸或电商" if query.businessLine == "all" else manage.reason,
            ),
            counts=counts,
        )

    def _counts(self, account, business_line="trade", assigned=(), index=None):
        """概况计数：只数来源中有效的供应商（ID 集合交给来源门面过滤后计数）。"""
        with self.engine.connect() as connection:
            bound = supplier_group_dao.supplier_ids(connection)
            notify_off = supplier_setting_dao.disabled_ids(connection)
        if index is not None:
            bound, notify_off = index["bound"], index["muted"]

        def total(**scope):
            return self.directory.suppliers(account, "", 1, 1, business_line=business_line, **scope)["total"]

        return {
            "all": total(),
            "bound": total(include_ids=bound),
            "unbound": total(exclude_ids=bound),
            "notifyOff": total(include_ids=notify_off),
            "assigned": total(include_ids=assigned),
            "unassigned": total(exclude_ids=assigned),
        }

    def set_notify(self, body, actor):
        """人工开启或关闭供应商通知；带版本保存，只影响之后的财务审核。"""
        if not SupplierGroupService.capability(actor).allowed:
            raise ApiError(403, "服务身份只读，不能维护供应商档案")
        supplier_id = int(body.supplierId)
        if (
            supplier_id
            not in self.directory.describe(supplier_ids=[supplier_id], business_line=body.businessLine)[
                "suppliers"
            ]
        ):
            raise ApiError(404, "供应商不存在")
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        try:
            with transaction(self.engine, "task") as connection:
                current = supplier_setting_dao.get(connection, supplier_id, lock=True)
                if current is None:
                    if body.revision != 0:
                        raise ApiError(409, CONFLICT)
                    supplier_setting_dao.insert_setting(connection, supplier_id, body.enabled, actor, now)
                elif not supplier_setting_dao.update_setting(
                    connection, supplier_id, body.enabled, body.revision, actor, now
                ):
                    raise ApiError(409, CONFLICT)
                saved = supplier_setting_dao.get(connection, supplier_id)
        except IntegrityError:
            raise ApiError(409, CONFLICT) from None
        except SQLAlchemyError:
            raise ApiError(503, "供应商通知设置保存失败，请检查业务数据库") from None
        return SupplierNotify(**notify(saved).model_dump())
