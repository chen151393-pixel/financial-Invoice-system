"""人员关联的组合目录、当前生效版本与历史读取；搜索与分页均在后端。"""

from datetime import UTC, datetime, timedelta

from backend.core.errors import ApiError
from backend.core.search_terms import search_terms
from backend.modules.identity.public import assignment_members
from backend.modules.source.public import supplier_owner_directory

from ..dao import supplier_company_config_dao, supplier_group_dao, supplier_owner_dao
from ..vo.supplier_owner_vo import OwnerCounts, OwnerHistory, OwnerItem, OwnerList, OwnerOptions, OwnerVersion
from .supplier_company_reader import resolve


def china_today(now=None):
    return ((now or datetime.now(UTC)) + timedelta(hours=8)).date()


def version_item(row):
    return OwnerVersion(
        id=str(row["id"]),
        memberId=str(row["member_id"]),
        memberName=row["member_name"],
        effectiveDate=row["effective_date"].isoformat(),
        revision=row["id"],
        reason=row["reason"],
        actor=row["actor"],
        createdAt=row["created_at"].replace(tzinfo=UTC).isoformat(),
    )


def choices(connection, business_line="trade"):
    directory = supplier_owner_directory(connection, business_line)
    return directory, assignment_members(connection, directory_group="purchase", business_line=business_line)


def member_options(connection, query, business_line):
    return [
        {"id": int(row["id"]), "name": row["name"]}
        for row in assignment_members(
            connection, directory_group="purchase", query=query, business_line=business_line
        )
        if row["active"]
    ]


def options(connection, business_line="trade"):
    directory, members = choices(connection, business_line)
    return OwnerOptions(
        businessLine=business_line,
        transfer={
            "allowed": business_line == "trade",
            "reason": "可显式交接未完成任务"
            if business_line == "trade"
            else "电商开票任务尚未接入，本次只维护人员分工",
        },
        suppliers=[
            {"id": r["id"], "name": r["name"], "account": r["ns_account"] or ""}
            for r in directory["suppliers"]
            if r["is_active"]
        ],
        companies=[
            {"id": r["id"], "name": r["name"], "account": r["ns_account"] or ""}
            for r in directory["companies"]
            if r["is_active"]
        ],
        members=[{"id": int(r["id"]), "name": r["name"]} for r in members if r["active"]],
        today=china_today().isoformat(),
    )


def _items(connection, query, supplier_ids=None):
    directory, _ = choices(connection, query.businessLine)
    suppliers = {r["id"]: r for r in directory["suppliers"]}
    companies = {r["id"]: r for r in directory["companies"]}
    associations = {
        (r["supplier_id"], r["company_id"]): r for r in supplier_owner_dao.associations(connection)
    }
    configured = supplier_company_config_dao.by_suppliers(connection)
    pairs = (
        {(r["supplier_id"], r["company_id"]) for r in directory["pairs"]}
        | set(associations)
        | set(configured)
    )
    defaults = supplier_group_dao.by_suppliers(connection, list(suppliers))
    versions = {}
    for row in supplier_owner_dao.records(connection):
        versions.setdefault((row["supplier_id"], row["company_id"]), []).append(row)
    today, items = china_today(), []
    terms = [term.casefold() for term in search_terms(query.supplierName)]
    counts = OwnerCounts()
    for supplier_id, company_id in pairs:
        supplier, company = suppliers.get(supplier_id), companies.get(company_id)
        if supplier is None or company is None:
            continue
        if query.supplierId is not None and supplier_id != query.supplierId:
            continue
        if supplier_ids is not None and supplier_id not in supplier_ids:
            continue
        association = associations.get((supplier_id, company_id))
        history = versions.get((supplier_id, company_id), [])
        applicable = [r for r in history if r["effective_date"] <= today]
        current = applicable[-1] if applicable else None
        # 同一天后追加的版本替代该日旧计划；所有原版本仍保留在历史中。
        scheduled = {r["effective_date"]: r for r in history if r["effective_date"] > today}
        status = "assigned" if current else "scheduled" if scheduled else "unassigned"
        group_bound = (
            resolve(
                supplier_id,
                company_id,
                configured.get((supplier_id, company_id)),
                defaults.get(supplier_id),
                None,
            )[0]
            is not None
        )
        counts.all += 1
        counts.assigned += status == "assigned"
        counts.unassigned += status == "unassigned"
        counts.bound += group_bound
        counts.unbound += not group_bound
        if terms and not any(term in supplier["name"].casefold() for term in terms):
            continue
        if query.companyId is not None and company_id != query.companyId:
            continue
        if query.memberId is not None and (current is None or current["member_id"] != query.memberId):
            continue
        if query.status == "scheduled" and not scheduled:
            continue
        if query.status in ("assigned", "unassigned") and query.status != status:
            continue
        if query.groupStatus != "all" and (query.groupStatus == "bound") != group_bound:
            continue
        items.append(
            OwnerItem(
                businessLine=query.businessLine,
                supplierId=supplier_id,
                supplierName=supplier["name"],
                nsInternalId=supplier["ns_internal_id"] or "",
                account=supplier["ns_account"] or "",
                companyId=company_id,
                companyName=company["name"],
                revision=association["revision"] if association else 0,
                groupBound=group_bound,
                current=version_item(current) if current else None,
                scheduled=[version_item(r) for r in scheduled.values()],
                status=status,
            )
        )
    items.sort(key=lambda item: (item.supplierName, item.companyName, item.supplierId, item.companyId))
    return items, counts


def for_suppliers(connection, business_line, supplier_ids):
    from ..dto.supplier_owner_dto import OwnerQuery

    return _items(
        connection,
        OwnerQuery(businessLine=business_line),
        set(supplier_ids) if supplier_ids is not None else None,
    )[0]


def browse(connection, query):
    items, counts = _items(connection, query)
    total = len(items)
    start = (query.page - 1) * query.pageSize
    return OwnerList(
        items=items[start : start + query.pageSize],
        total=total,
        page=query.page,
        pageSize=query.pageSize,
        pages=max(1, (total + query.pageSize - 1) // query.pageSize),
        today=china_today().isoformat(),
        counts=counts,
    )


def history(connection, supplier_id, company_id, business_line="trade"):
    directory, _ = choices(connection, business_line)
    if not any(r["id"] == supplier_id for r in directory["suppliers"]):
        raise ApiError(404, "当前业务线下没有该供应商")
    row = supplier_owner_dao.pair(connection, supplier_id, company_id)
    if row is None:
        return OwnerHistory(items=[])
    return OwnerHistory(
        items=[
            version_item(r) for r in reversed(supplier_owner_dao.records(connection, supplier_id, company_id))
        ]
    )


def validate_target(connection, body):
    directory, members = choices(connection, body.businessLine)
    member = next((r for r in members if int(r["id"]) == body.memberId and r["active"]), None)
    if member is None:
        line = "电商" if body.businessLine == "ecommerce" else "外贸"
        raise ApiError(400, f"负责人不存在或不符合条件：须为采购部门在职成员，且已设置采购负责{line}业务")
    suppliers = {r["id"]: r for r in directory["suppliers"] if r["is_active"]}
    companies = {r["id"]: r for r in directory["companies"] if r["is_active"]}
    rows = []
    for item in sorted(body.items, key=lambda item: (item.supplierId, item.companyId)):
        supplier, company = suppliers.get(item.supplierId), companies.get(item.companyId)
        if (
            supplier is None
            or company is None
            or (body.businessLine == "trade" and supplier["ns_account"] != company["ns_account"])
        ):
            raise ApiError(400, "供应商须属于当前业务线，采购抬头须有效；外贸还须属于同一 NS 账套")
        row = supplier_owner_dao.pair(connection, item.supplierId, item.companyId)
        if (row["revision"] if row else 0) != item.revision:
            raise ApiError(409, "人员关联已被修改，请刷新列表后重新预览")
        rows.append((item, row))
    return member, rows
