"""供应商级人员分工的目录、当前生效版本与历史读取；搜索与分页均在后端。"""

from datetime import UTC, datetime, timedelta

from backend.core.errors import ApiError
from backend.core.search_terms import search_terms
from backend.modules.identity.public import assignment_members
from backend.modules.review.public import ECOMMERCE_INVOICING_TITLES
from backend.modules.source.public import supplier_owner_directory

from ..dao import supplier_group_dao, supplier_owner_dao
from ..policy.supplier_assignment_policy import active_owner_at, scheduled_owner_versions
from ..vo.supplier_owner_vo import OwnerCounts, OwnerHistory, OwnerItem, OwnerList, OwnerOptions, OwnerVersion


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
        purchaseTitle=row["purchase_title"],
        enabled=row["enabled"],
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
            "reason": "可显式交接未完成任务" if business_line == "trade" else "电商分工用于新任务",
        },
        suppliers=[
            {"id": r["id"], "name": r["name"], "account": r["ns_account"] or ""}
            for r in directory["suppliers"]
            if r["is_active"]
        ],
        members=[{"id": int(r["id"]), "name": r["name"]} for r in members if r["active"]],
        today=china_today().isoformat(),
    )


def _scope_item(supplier, business_line, title, history, today, group_bound):
    current = active_owner_at(history, today)
    scheduled = list(scheduled_owner_versions(history, today))
    return OwnerItem(
        businessLine=business_line,
        supplierId=supplier["id"],
        supplierName=supplier["name"],
        nsInternalId=supplier["ns_internal_id"] or "",
        account=supplier["ns_account"] or "",
        revision=max((row["id"] for row in history), default=0),
        groupBound=group_bound,
        current=version_item(current) if current else None,
        scheduled=[version_item(row) for row in scheduled],
        status="assigned"
        if current
        else "scheduled"
        if any(row["enabled"] for row in scheduled)
        else "unassigned",
        purchaseTitle=title,
    )


def _items(connection, query, supplier_ids=None, *, include_titles=False, include_empty_titles=False):
    directory, _ = choices(connection, query.businessLine)
    suppliers = {r["id"]: r for r in directory["suppliers"]}
    defaults = supplier_group_dao.by_suppliers(connection, list(suppliers))
    versions = {}
    for row in supplier_owner_dao.records(connection):
        versions.setdefault((row["supplier_id"], row["purchase_title"]), []).append(row)
    today, items = china_today(), []
    terms = [term.casefold() for term in search_terms(query.supplierName)]
    counts = OwnerCounts()
    for supplier_id, supplier in suppliers.items():
        if query.supplierId is not None and supplier_id != query.supplierId:
            continue
        if supplier_ids is not None and supplier_id not in supplier_ids:
            continue
        group_bound = supplier_id in defaults
        titles = ECOMMERCE_INVOICING_TITLES if include_titles and query.businessLine == "ecommerce" else ()
        scopes = [
            _scope_item(
                supplier,
                query.businessLine,
                title,
                versions.get((supplier_id, title), []),
                today,
                group_bound,
            )
            for title in (None, *titles)
            if title is None or include_empty_titles or (supplier_id, title) in versions
        ]
        if not include_empty_titles:
            scopes = [row for row in scopes if row.purchaseTitle is None or row.status != "unassigned"]
        status = next(
            (value for value in ("assigned", "scheduled") if any(r.status == value for r in scopes)),
            "unassigned",
        )
        counts.all += 1
        counts.assigned += status == "assigned"
        counts.unassigned += status == "unassigned"
        counts.bound += group_bound
        counts.unbound += not group_bound
        if terms and not any(term in supplier["name"].casefold() for term in terms):
            continue
        if query.memberId is not None and not any(
            row.current and row.current.memberId == str(query.memberId) for row in scopes
        ):
            continue
        if query.status == "scheduled" and not any(row.scheduled for row in scopes):
            continue
        if query.status in ("assigned", "unassigned") and query.status != status:
            continue
        if query.groupStatus != "all" and (query.groupStatus == "bound") != group_bound:
            continue
        items.extend(scopes)
    items.sort(key=lambda item: (item.supplierName, item.supplierId))
    return items, counts


def for_suppliers(connection, business_line, supplier_ids, *, include_empty_titles=False):
    from ..dto.supplier_owner_dto import OwnerQuery

    return _items(
        connection,
        OwnerQuery(businessLine=business_line),
        set(supplier_ids) if supplier_ids is not None else None,
        include_titles=True,
        include_empty_titles=include_empty_titles,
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


def history(connection, supplier_id, business_line="trade"):
    directory, _ = choices(connection, business_line)
    if not any(r["id"] == supplier_id for r in directory["suppliers"]):
        raise ApiError(404, "当前业务线下没有该供应商")
    return OwnerHistory(
        items=[version_item(r) for r in reversed(supplier_owner_dao.records(connection, supplier_id))]
    )


def validate_target(connection, body):
    directory, members = choices(connection, body.businessLine)
    member = next((r for r in members if int(r["id"]) == body.memberId and r["active"]), None)
    if member is None:
        line = "电商" if body.businessLine == "ecommerce" else "外贸"
        raise ApiError(400, f"负责人不存在或不符合条件：须为采购部门在职成员，且已设置采购负责{line}业务")
    suppliers = {r["id"]: r for r in directory["suppliers"] if r["is_active"]}
    rows = []
    for item in sorted(body.items, key=lambda item: item.supplierId):
        if item.supplierId not in suppliers:
            raise ApiError(400, "供应商须属于当前业务线且有效")
        row = validate_scope(
            connection, body.businessLine, item.supplierId, item.purchaseTitle, item.revision
        )
        rows.append((item, row))
    return member, rows


def validate_scope(connection, business_line, supplier_id, title, revision):
    if title and (business_line != "ecommerce" or title not in ECOMMERCE_INVOICING_TITLES):
        raise ApiError(400, "请选择允许开票的电商采购抬头")
    row = supplier_owner_dao.pair(connection, supplier_id, title)
    if (row["revision"] if row else 0) != revision:
        raise ApiError(409, "人员关联已被修改，请刷新列表后重新预览")
    return row
