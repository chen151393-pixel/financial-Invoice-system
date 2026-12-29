"""发票票头：去重查询、新增、列表、详情与加锁。"""

from sqlalchemy import and_, case, extract, func, insert, literal_column, or_, select

from backend.core.names import normalize_name

from ..entity import headers, items, raw_records


def by_keys(connection, account, keys):
    """已有发票及其原始数据摘要，按 invoice_key 返回。"""
    if not keys:
        return {}
    query = (
        select(
            headers.c.id,
            headers.c.invoice_key,
            headers.c.source,
            headers.c.business_type,
            headers.c.current_version_id,
            headers.c.detail_status,
            raw_records.c.payload_sha256,
        )
        .select_from(headers.outerjoin(raw_records, raw_records.c.id == headers.c.raw_record_id))
        .where(headers.c.lemon_account == account, headers.c.invoice_key.in_(keys))
    )
    return {row["invoice_key"]: dict(row) for row in connection.execute(query).mappings()}


def insert_header(connection, values, now):
    return connection.execute(
        insert(headers).values(created_at=now, updated_at=now, **values)
    ).inserted_primary_key[0]


def _account_buyers():
    """每个柠檬云 API 账套最近一张带购买方的票头 ID；一个账套只属于一家公司，Excel 固定标识不能这样推断。"""
    return (
        select(func.max(headers.c.id))
        .where(
            headers.c.buyer_name.is_not(None),
            or_(headers.c.lemon_account.like("open2:%"), headers.c.lemon_account.like("professional:%")),
        )
        .group_by(headers.c.lemon_account)
        .correlate(None)
    )


def _buyer_condition(name):
    """按规范化抬头精确筛选；缺少购买方的旧 API 票按所属账套的抬头归入。"""
    normalized = normalize_name(name)
    owned = headers.alias("buyer_accounts")
    accounts_of = select(owned.c.lemon_account).where(
        owned.c.id.in_(_account_buyers()), owned.c.buyer_name_normalized == normalized
    )
    return or_(
        headers.c.buyer_name_normalized == normalized,
        and_(headers.c.buyer_name.is_(None), headers.c.lemon_account.in_(accounts_of)),
    )


def buyer_names(connection):
    """已入库发票的全部购买方抬头；括号、空格写法不同的同一抬头只保留最近写法。"""
    latest = (
        select(func.max(headers.c.id))
        .where(headers.c.buyer_name_normalized.is_not(None))
        .group_by(headers.c.buyer_name_normalized)
        .correlate(None)
    )
    return sorted(connection.scalars(select(headers.c.buyer_name).where(headers.c.id.in_(latest))))


def buyer_titles(connection, rows):
    """{发票 ID: 展示抬头}：票面购买方优先，缺失时用所属账套的抬头，仍无则为 None。不改写票头。"""
    known = {}
    if any(row["buyer_name"] is None for row in rows):
        known = dict(
            connection.execute(
                select(headers.c.lemon_account, headers.c.buyer_name).where(
                    headers.c.id.in_(_account_buyers())
                )
            ).all()
        )
    return {row["id"]: row["buyer_name"] or known.get(row["lemon_account"]) for row in rows}


def _conditions(query):
    conditions = []
    if normalize_name(query.buyer):
        conditions.append(_buyer_condition(query.buyer))
    if query.account:
        conditions.append(headers.c.lemon_account == query.account)
    # 独立字段取交集；原 q 保留兼容既有调用方的跨字段搜索。
    for name in ("invoice_no", "seller_name", "seller_tax_no"):
        value = getattr(query, name).strip()
        if value:
            conditions.append(headers.c[name].contains(value, autoescape=True))
    keyword = query.q.strip()
    if keyword:
        conditions.append(
            or_(
                headers.c.invoice_no.contains(keyword, autoescape=True),
                headers.c.seller_name.contains(keyword, autoescape=True),
                headers.c.seller_tax_no.contains(keyword, autoescape=True),
            )
        )
    if query.status == "red_letter":
        conditions.extend(
            [headers.c.status.in_(("normal", "red_offset")), headers.c.amount_including_tax < 0]
        )
    elif query.status:
        conditions.append(headers.c.status == query.status)
        if query.status in ("normal", "red_offset"):
            conditions.append(
                or_(headers.c.amount_including_tax >= 0, headers.c.amount_including_tax.is_(None))
            )
    if query.date_from:
        conditions.append(headers.c.invoice_date >= query.date_from)
    if query.date_to:
        conditions.append(headers.c.invoice_date <= query.date_to)
    return conditions


def ids_between(connection, start, end, *, number_terms=(), buyer=""):
    """按可选日期范围、购买方抬头及票面号码部分匹配查询 ID；多号码取并集。"""
    query = select(headers.c.id)
    if normalize_name(buyer):
        query = query.where(_buyer_condition(buyer))
    if start:
        query = query.where(headers.c.invoice_date >= start)
    if end:
        query = query.where(headers.c.invoice_date <= end)
    if number_terms:
        query = query.where(
            or_(*(headers.c.invoice_no.contains(term, autoescape=True) for term in number_terms))
        )
    return list(connection.execute(query).scalars())


def accounts(connection):
    """读取全部已入库账套，不受当前页或列表筛选影响。"""
    return list(
        connection.scalars(select(headers.c.lemon_account).distinct().order_by(headers.c.lemon_account))
    )


def amounts(connection, query, include_ids=None):
    """按币种汇总；include_ids 不为 None 时只汇总这些发票（由调用方按其他模块的条件给出）。"""
    if include_ids is not None and not include_ids:
        return []
    extra = [headers.c.id.in_(include_ids)] if include_ids is not None else []
    result = connection.execute(
        select(
            headers.c.currency,
            func.count().label("count"),
            func.sum(headers.c.amount_excluding_tax).label("net"),
            func.sum(headers.c.tax_amount).label("tax"),
            func.sum(headers.c.amount_including_tax).label("gross"),
        )
        .where(*_conditions(query), *extra)
        .group_by(headers.c.currency)
        .order_by(headers.c.currency)
    ).mappings()
    return [dict(row) for row in result]


def status_counts(connection, query):
    """当前筛选下按 (来源状态, 是否负金额) 计数；红字票按负金额识别，由策略归类。"""
    negative = case((headers.c.amount_including_tax < 0, True), else_=False).label("negative")
    result = connection.execute(
        select(headers.c.status, negative, func.count().label("count"))
        .where(*_conditions(query))
        .group_by(headers.c.status, negative)
    ).mappings()
    return [dict(row) for row in result]


# 人民币价税合计（当前柠檬云发票均为人民币；其他币种不混入合计，另行计数）
CNY_GROSS = func.sum(case((headers.c.currency == "CNY", headers.c.amount_including_tax), else_=None)).label(
    "gross"
)


def account_counts(connection, query):
    result = connection.execute(
        select(
            headers.c.lemon_account.label("account"),
            func.count().label("count"),
            CNY_GROSS,
            func.count(case((headers.c.currency != "CNY", 1))).label("other_count"),
        )
        .where(*_conditions(query))
        .group_by(headers.c.lemon_account)
        .order_by(func.count().desc(), headers.c.lemon_account)
    ).mappings()
    return [dict(row) for row in result]


def month_counts(connection, query, limit):
    # 以筛选后最新开票月为终点，通过开票日期索引限制参与聚合的范围。
    conditions = _conditions(query)
    latest = select(func.max(headers.c.invoice_date)).where(*conditions).correlate(None).scalar_subquery()
    if connection.dialect.name == "sqlite":
        first = func.date(latest, "start of month", f"-{limit - 1} months")
    else:
        first = func.date_format(func.timestampadd(literal_column("MONTH"), 1 - limit, latest), "%Y-%m-01")
    year = extract("year", headers.c.invoice_date).label("year")
    month = extract("month", headers.c.invoice_date).label("month")
    result = connection.execute(
        select(year, month, func.count().label("count"), CNY_GROSS)
        .where(*conditions, headers.c.invoice_date >= first)
        .group_by(year, month)
        .order_by(year.desc(), month.desc())
    ).mappings()
    return [dict(row) for row in result]


def date_counts(connection, query, *, currency=None):
    """工作台使用的逐日开票张数及人民币合计。"""
    result = connection.execute(
        select(headers.c.invoice_date.label("date"), func.count().label("count"), CNY_GROSS)
        .where(
            *_conditions(query),
            headers.c.invoice_date.is_not(None),
            *([headers.c.currency == currency] if currency else []),
        )
        .group_by(headers.c.invoice_date)
    ).mappings()
    return [dict(row) for row in result]


def status_page(connection, query, before_id, limit):
    """按列表筛选条件从新到旧（主键倒序）分批读取：票面状态、价税合计与有效明细行数。"""
    active_items = (
        select(func.count())
        .select_from(items)
        .where(items.c.invoice_id == headers.c.id, items.c.is_active.is_(True))
        .correlate(headers)
        .scalar_subquery()
    )
    conditions = _conditions(query) + ([headers.c.id < before_id] if before_id else [])
    result = connection.execute(
        select(
            headers.c.id,
            headers.c.status,
            headers.c.amount_including_tax,
            active_items.label("active_item_count"),
        )
        .where(*conditions)
        .order_by(headers.c.id.desc())
        .limit(limit)
    ).mappings()
    return [dict(row) for row in result]


def recall_page(connection, query, before_id, limit):
    """供任务生成后召回发票，只读票头，不统计或下载无关发票明细。"""
    conditions = _conditions(query) + ([headers.c.id < before_id] if before_id else [])
    result = connection.execute(
        select(headers.c.id, headers.c.seller_name, headers.c.remark, headers.c.detail_status)
        .where(*conditions)
        .order_by(headers.c.id.desc())
        .limit(limit)
    ).mappings()
    return [dict(row) for row in result]


def amount_page(connection, query, after_id, limit):
    """统计范围按主键分批读取，只返回匹配汇总需要的票头字段。"""
    result = connection.execute(
        select(
            headers.c.id,
            headers.c.currency,
            headers.c.status,
            headers.c.detail_status,
            headers.c.current_version_id,
            headers.c.amount_including_tax,
        )
        .where(*_conditions(query), headers.c.id > after_id)
        .order_by(headers.c.id)
        .limit(limit)
    ).mappings()
    return [dict(row) for row in result]


def page(connection, query, include_ids=None):
    """返回 (总数, 按币种汇总, 本页票头含明细行数)；同日期按主键倒序稳定分页。
    include_ids 不为 None 时只在这些发票内分页（空集合直接返回空结果）。"""
    if include_ids is not None and not include_ids:
        return 0, [], []
    conditions = _conditions(query) + ([headers.c.id.in_(include_ids)] if include_ids is not None else [])
    totals = amounts(connection, query, include_ids)
    total = sum(row["count"] for row in totals)
    line_count = (
        select(func.count())
        .select_from(items)
        .where(items.c.invoice_id == headers.c.id, items.c.is_active.is_(True))
        .correlate(headers)
        .scalar_subquery()
    )
    rows = connection.execute(
        select(
            headers.c.id,
            headers.c.invoice_no,
            headers.c.invoice_date,
            headers.c.seller_name,
            headers.c.seller_tax_no,
            headers.c.buyer_name,
            headers.c.lemon_account,
            headers.c.invoice_type,
            headers.c.business_type,
            headers.c.status,
            headers.c.currency,
            headers.c.amount_excluding_tax,
            headers.c.tax_amount,
            headers.c.amount_including_tax,
            headers.c.imported_at,
            headers.c.source,
            line_count.label("line_count"),
        )
        .where(*conditions)
        .order_by(headers.c.invoice_date.desc(), headers.c.id.desc())
        .offset((query.page - 1) * query.page_size)
        .limit(query.page_size)
    ).mappings()
    rows = [dict(row) for row in rows]
    titles = buyer_titles(connection, rows)
    return total, totals, [{**row, "buyer_title": titles[row["id"]]} for row in rows]


def by_ids(connection, invoice_ids, *, lock=False):
    if not invoice_ids:
        return []
    query = select(headers).where(headers.c.id.in_(invoice_ids)).order_by(headers.c.id)
    if lock:
        query = query.with_for_update()
    return [dict(row) for row in connection.execute(query).mappings()]


def by_numbers(connection, numbers, *, invoice_ids=None):
    """发票号码精确命中的票头（含作废、红冲），供人工上传发票文件时识别归属。"""
    if not numbers or (invoice_ids is not None and not invoice_ids):
        return []
    query = (
        select(headers.c.id, headers.c.invoice_no, headers.c.status, headers.c.seller_name)
        .where(headers.c.invoice_no.in_(sorted(set(numbers))))
        .order_by(headers.c.id)
    )
    if invoice_ids is not None:
        query = query.where(headers.c.id.in_(sorted(invoice_ids)))
    return [dict(row) for row in connection.execute(query).mappings()]
