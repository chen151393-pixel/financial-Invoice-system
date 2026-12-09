"""海关回执：文件解析、明细比对规则、导入换版、列表筛选与重新匹配。"""

import base64
import io
from datetime import datetime
from decimal import Decimal

import pytest
from backend.core.errors import ApiError
from backend.modules.review.dto.customs_receipt_dto import (
    CustomsImportRequest,
    CustomsReceiptQuery,
    CustomsRematchRequest,
)
from backend.modules.review.policy.customs_match_policy import auto_review, compare, compare_lines
from backend.modules.review.service.customs_receipt_parser import parse
from backend.modules.review.service.customs_receipt_service import (
    CustomsReceiptService,
    refresh_matches,
)
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_source_storage import ns as ns
from openpyxl import Workbook
from sqlalchemy import text

HEADERS = [
    "出口报关单号",
    "项号",
    "出口日期",
    "数据检查状态",
    "征免类型",
    "申报业务",
    "商品代码",
    "海关商品名称",
    "规格型号",
    "出口合同号",
    "监管方式",
    "成交方式",
    "成交单位",
    "成交数量",
    "成交货币",
    "成交总价",
    "美元离岸价",
    "法定单位",
    "法定出口数量",
    "关单信息",
    "使用标志",
    "境外收货人",
]


def row(number, item, name, unit, quantity, consignee="", total=100):
    return [
        number,
        item,
        "2026-10-29",
        "检查通过",
        "征税",
        "--",
        "4810990000",
        name,
        "",
        "YEX260827",
        "0110",
        "FOB",
        unit,
        quantity,
        "USD",
        total,
        total,
        "千克",
        quantity,
        "存在",
        "未使用",
        consignee,
    ]


def xlsx(rows, headers=HEADERS):
    book = Workbook()
    sheet = book.active
    sheet.append(headers)
    for values in rows:
        sheet.append(values)
    buffer = io.BytesIO()
    book.save(buffer)
    return base64.b64encode(buffer.getvalue()).decode()


def ns_line(line_id, name, quantity, unit):
    return {
        "id": line_id,
        "line_no": str(line_id),
        "item_code": "",
        "name": name,
        "specification": "",
        "quantity": Decimal(quantity) if quantity is not None else None,
        "unit": unit,
    }


def item(no, name, quantity, unit):
    return {"item_no": no, "name": name, "deal_quantity": Decimal(quantity), "deal_unit": unit}


# ---------- 比对规则 ----------


def test_one_ns_line_split_into_customs_items_matches_on_total():
    groups = compare_lines(
        [ns_line(1, "相纸", "4360.30", "千克")],
        [item("01", "相纸", "4315.80000", "千克"), item("02", "相纸", "44.50000", "千克")],
    )
    assert [g["status"] for g in groups] == ["split"]
    assert groups[0]["items"] == ["01", "02"] and "4360.3 千克" in groups[0]["note"]
    status, ns_id, _ = compare(
        [{"id": 9, "record_no": "CD1", "lines": [ns_line(1, "相纸", "4360.3", "千克")]}],
        [item("01", "相纸", "4315.8", "千克"), item("02", "相纸", "44.5", "千克")],
    )
    assert (status, ns_id) == ("split_matched", 9)
    # 拆行、合并不是一对一行，不能自动审核
    assert auto_review(status, {})[0] is False and "拆行或合并" in auto_review(status, {})[1]


def test_merged_quantity_and_unit_differences_and_missing_rows():
    groups = compare_lines(
        [
            ns_line(1, "转印纸", "100", "张"),
            ns_line(2, "转印纸", "50", "张"),
            ns_line(3, "纹身贴纸", "350000", "个"),
            ns_line(4, "PVC卡", "10", "套"),
            ns_line(5, "墨水", "1", "瓶"),
        ],
        [
            item("01", "转印纸", "150", "张"),
            item("02", "纹身 贴纸", "350000", "套"),
            item("03", "PVC卡", "9", "套"),
            item("04", "相纸", "1", "千克"),
        ],
    )
    assert [g["status"] for g in groups] == [
        "merged",
        "unit_mismatch",
        "quantity_mismatch",
        "missing_in_ns",
        "missing_in_customs",
    ]
    assert "个" in groups[1]["note"] and "套" in groups[1]["note"]
    assert "NS 10 套，海关合计 9 套" == groups[2]["note"]


def test_declaration_level_statuses():
    items = [item("01", "相纸", "1", "千克")]
    assert compare([], items)[0] == "ns_missing"
    duplicate = [{"id": 1, "record_no": "CD1", "lines": []}, {"id": 2, "record_no": "CD2", "lines": []}]
    status, ns_id, result = compare(duplicate, items)
    assert (status, ns_id) == ("ns_duplicate", None) and "CD1、CD2" in result["note"]
    exact = [{"id": 3, "record_no": "CD3", "lines": [ns_line(1, "相纸", "1.000", "千克")]}]
    assert compare(exact, items)[0] == "matched"
    missing_qty = [{"id": 3, "record_no": "CD3", "lines": [ns_line(1, "相纸", None, "千克")]}]
    assert compare(missing_qty, items)[0] == "different"


def test_total_mismatch_only_marks_one_to_one_same_currency_pairs():
    ns = {**ns_line(1, "相纸", 10, "千克"), "currency": "USD", "amount": Decimal("0")}
    customs = {**item("01", "相纸", 10, "千克"), "currency": "usd", "deal_total": Decimal("0.000001")}
    matched = compare_lines([ns], [customs])[0]
    assert matched["status"] == "total_mismatch" and matched["totalMismatch"]
    assert matched["label"] == "总价不一致" and "NS USD 0.00" in matched["note"]
    assert matched["nsLines"][0]["total"] == "0.00"
    for other in ({**customs, "currency": "EUR"}, {**customs, "deal_total": None}):
        group = compare_lines([ns], [other])[0]
        assert group["status"] == "matched" and group["totalMismatch"] is None
    split = compare_lines(
        [ns],
        [{**customs, "deal_quantity": Decimal(5)}, {**customs, "item_no": "02", "deal_quantity": Decimal(5)}],
    )[0]
    assert split["status"] == "split" and split["totalMismatch"] is None


def test_same_name_and_unit_pairs_unique_quantities_before_checking_total_price():
    ns_rows = [
        {**ns_line(1, "相纸", "44.5", "千克"), "currency": "USD", "amount": Decimal("269.05")},
        {**ns_line(2, "相纸", "4315.8", "千克"), "currency": "USD", "amount": Decimal("6324.11")},
    ]
    items = [
        {**item("01", "相纸", "4315.80000", "千克"), "currency": "USD", "deal_total": Decimal("7423.18")},
        {**item("02", "相纸", "44.50000", "千克"), "currency": "USD", "deal_total": Decimal("769.41")},
    ]
    status, _, result = compare([{"id": 9, "record_no": "CD1", "lines": ns_rows}], items)
    groups = result["groups"]
    # 一对一按行比价：数量一致但总价不同，报关单有差异，不能自动审核
    assert status == "different" and [g["status"] for g in groups] == ["total_mismatch", "total_mismatch"]
    assert auto_review(status, result)[0] is False
    assert [(g["nsLines"][0]["id"], g["items"], g["totalMismatch"]) for g in groups] == [
        (2, ["01"], True),
        (1, ["02"], True),
    ]


def test_auto_review_requires_one_to_one_rows_with_equal_totals():
    def line(line_id, quantity, amount):
        return {**ns_line(line_id, "相纸", quantity, "千克"), "currency": "USD", "amount": amount}

    def receipt_item(no, quantity, total):
        return {**item(no, "相纸", quantity, "千克"), "currency": "USD", "deal_total": total}

    declaration = {"id": 9, "record_no": "CD1", "lines": [line(1, "10", Decimal("100")), line(2, "20", None)]}
    items = [receipt_item("01", "10", Decimal("100.00")), receipt_item("02", "20", Decimal("200"))]
    status, _, result = compare([declaration], items)
    assert status == "matched" and [g["totalMismatch"] for g in result["groups"]] == [False, None]
    allowed, reason = auto_review(status, result)
    assert not allowed and "海关项 02 总价未能比对" in reason

    declaration["lines"][1] = line(2, "20", Decimal("200"))
    status, _, result = compare([declaration], items)
    assert auto_review(status, result) == (True, "")

    # 行数不一致（NS 2 行合并为海关 1 项）不是一对一，转人工
    merged = [receipt_item("01", "30", Decimal("300"))]
    status, _, result = compare([declaration], merged)
    assert status == "split_matched" and not auto_review(status, result)[0]


def test_duplicate_quantities_remain_grouped_after_unique_pairs():
    ns_rows = [ns_line(i, "相纸", quantity, "千克") for i, quantity in enumerate([10, 20, 10], 1)]
    items = [item(str(i), "相纸", quantity, "千克") for i, quantity in enumerate([10, 20, 10], 1)]

    groups = compare_lines(ns_rows, items)
    assert [g["status"] for g in groups] == ["split", "matched"]
    assert [g["items"] for g in groups] == [["1", "3"], ["2"]]
    assert groups[0]["totalMismatch"] is None


# ---------- 文件解析 ----------


def test_parse_groups_items_by_declaration_and_normalizes_values():
    content = xlsx(
        [
            row("310120260514395336", "01", "相纸", "千克", 4315.8, "ACME LTD"),
            row("310120260514395336", 2, "相纸", "千克", "44.50000", "ACME LTD"),
            row("224420260017149355", "01", "转印纸", "张", "16,000.000", "--"),
        ]
    )
    parsed = parse("回执.xlsx", content)
    assert parsed["rows"] == 3 and "申报业务" in parsed["ignored"] and "境外收货人" in parsed["columns"]
    first, second = parsed["declarations"]
    assert first["consignee"] == "ACME LTD" and [line["item_no"] for line in first["lines"]] == ["01", "02"]
    assert first["lines"][1]["deal_quantity"] == Decimal("44.5")
    assert second["consignee"] is None and second["lines"][0]["deal_quantity"] == Decimal("16000")


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([row(310120260514395336, "01", "相纸", "千克", 1)], "须为文本格式"),
        (
            [row("3101202605", "01", "相纸", "千克", 1), row("3101202605", "1", "相纸", "千克", 2)],
            "项号 01 重复且明细内容不一致（第2行与第3行）",
        ),
        (
            [
                row("3101202605", "01", "相纸", "千克", 1, "A"),
                row("3101202605", "02", "相纸", "千克", 2, "B"),
            ],
            "境外收货人前后不一致",
        ),
        ([row("3101202605", "01", "相纸", "", 1)], "缺少成交单位"),
        ([row("3101202605", "01", "相纸", "千克", "abc")], "成交数量不是有效数值"),
    ],
)
def test_parse_rejects_invalid_rows(rows, message):
    with pytest.raises(ApiError) as error:
        parse("回执.xlsx", xlsx(rows))
    assert message in error.value.message


def test_parse_requires_header_columns():
    with pytest.raises(ApiError) as error:
        parse("回执.xlsx", xlsx([["1"]], headers=["出口报关单号", "项号"]))
    assert "没有找到海关回执表头" in error.value.message


def test_parse_accepts_csv_with_title_row():
    lines = [
        "海关回执导出",
        ",".join(HEADERS),
        ",".join(str(v) for v in row("3101202605", "01", "相纸", "千克", 3)),
    ]
    content = base64.b64encode("\n".join(lines).encode("gb18030")).decode()
    parsed = parse("回执.csv", content)
    assert parsed["declarations"][0]["lines"][0]["deal_quantity"] == Decimal("3")


# ---------- 导入、列表、重新匹配 ----------


def _import(service, rows, filename="回执.xlsx"):
    return service.import_file(CustomsImportRequest(filename=filename, content=xlsx(rows)), "admin")


def test_import_history_groups_sources_paginates_and_resolves_actor(schema_engine, monkeypatch):
    from backend.modules.identity.dao import user_dao
    from backend.modules.review.service import customs_receipt_service

    service = CustomsReceiptService(schema_engine)
    assert service.import_history().total == 0
    actor = "user:fs:customs-importer"
    for day in range(21, 27):
        now = datetime(2026, 11, day, 2, 17, 41)
        monkeypatch.setattr(customs_receipt_service, "_now", lambda value=now: value)
        rows = [row(f"REAL{day}", "01", "相纸", "张", 1)]
        if day == 26:
            rows.append(row("SECOND26", "01", "相纸", "张", 2))
        service.import_file(
            CustomsImportRequest(filename=f"导出{day}.xlsx", content=xlsx(rows)),
            actor if day == 26 else "admin",
        )
    with schema_engine.begin() as connection:
        user_dao.save(
            connection,
            {
                "user_id": "customs-importer",
                "open_id": None,
                "union_id": None,
                "name": "王燕",
                "avatar_url": None,
                "active": False,
                "inactive_reason": "已停用",
            },
            now,
        )
    first = service.import_history()
    assert (first.total, first.page, first.pageSize, first.pages) == (6, 1, 5, 2)
    assert [item.fileName for item in first.items] == [f"导出{day}.xlsx" for day in range(26, 21, -1)]
    latest = first.items[0]
    assert (latest.importedBy, latest.importedByName, latest.receiptCount) == (actor, "王燕", 2)
    assert latest.importedAt == "2026-11-26T02:17:41+00:00"
    second = service.import_history(2)
    assert len(second.items) == 1 and second.items[0].fileName == "导出21.xlsx"
    assert second.items[0].importedByName == "admin"
    assert service.browse(CustomsReceiptQuery(exactDeclarationNo="REAL21")).total == 1
    assert service.import_history().total == 6
    with pytest.raises(ApiError):
        _import(service, [row("BAD", "01", "相纸", "", 1)], "失败.xlsx")
    assert service.import_history().total == 6
    # 来源仅由当前保留的回执恢复，已删除数据不继续出现在记录区。
    with schema_engine.begin() as connection:
        connection.execute(text("DELETE FROM review_customs_receipt_lines"))
        connection.execute(text("DELETE FROM review_customs_receipts"))
    assert service.import_history().items == []


def test_import_matches_ns_declaration_and_saves_consignee(schema_engine, ns):
    engine = schema_engine
    # 来源报关单 CD870：真实报关单号 REAL870，报关行“墨水”“清洗液”各 10 个
    save(ns, engine, bundle([purchase("200", "870")], [customs("870")]))
    service = CustomsReceiptService(engine)
    result = _import(
        service,
        [
            row("REAL870", "01", "墨水", "个", 6, "ACME LTD"),
            row("REAL870", "1", "墨水", "个", "6.00", "ACME LTD"),
            row("REAL870", "02", "墨水", "个", 4, "ACME LTD"),
            row("REAL870", "03", "清洗液", "个", 10, "ACME LTD", total=15),
            row("REAL999", "01", "相纸", "千克", 1, "OTHER CO"),
        ],
    )
    assert (result.created, result.replaced, result.unchanged) == (2, 0, 0)
    assert result.rows == 4
    first, second = result.declarations
    assert (first.status, first.consignee.state) == ("split_matched", "saved")
    assert (second.status, second.consignee.state) == ("ns_missing", "pending")

    page = service.browse(CustomsReceiptQuery())
    assert page.counts.receipts == 2 and page.counts.items == 4
    assert page.counts.matched == page.counts.splitMatched == 1 and page.counts.nsMissing == 1
    receipt = next(r for r in page.items if r.declarationNo == "REAL870")
    assert receipt.nsRecordNo == "CD870" and receipt.consignee.value == "ACME LTD"
    assert receipt.contractNo == "YEX260827"
    assert [g.status for g in receipt.groups] == ["split", "matched"]
    assert [i.itemNo for i in receipt.groups[0].items] == ["01", "02"]
    assert receipt.groups[0].nsLines[0].quantity == "10" and receipt.groups[0].nsLines[0].unit == "个"
    assert receipt.totalComparison == "partial"

    only_missing = service.browse(CustomsReceiptQuery(status="ns_missing"))
    assert [r.declarationNo for r in only_missing.items] == ["REAL999"]
    assert only_missing.items[0].groups[0].items[0].name == "相纸"
    assert service.browse(CustomsReceiptQuery(consignee="ACME")).total == 1
    assert service.browse(CustomsReceiptQuery(name="清洗")).total == 1
    assert service.browse(CustomsReceiptQuery(declarationNo="REAL9\nNONE")).total == 1


def test_reimport_replaces_changed_content_and_keeps_unchanged(schema_engine, ns):
    engine = schema_engine
    save(ns, engine, bundle([purchase("200", "870")], [customs("870")]))
    service = CustomsReceiptService(engine)
    # 来源报关行总价 USD 15，与回执一致
    rows = [
        row("REAL870", "01", "墨水", "个", 10, total=15),
        row("REAL870", "02", "清洗液", "个", 10, total=15),
    ]
    _import(service, rows)
    again = _import(service, [*rows, rows[0]])
    assert again.unchanged == 1 and again.declarations[0].status == "matched"
    assert again.rows == again.declarations[0].itemCount == 2
    changed = _import(
        service, [row("REAL870", "01", "墨水", "个", 9), row("REAL870", "02", "清洗液", "套", 10)]
    )
    assert changed.replaced == 1 and changed.declarations[0].status == "different"
    receipt = service.browse(CustomsReceiptQuery()).items[0]
    assert receipt.revision == 2 and receipt.itemCount == 2
    assert [g.status for g in receipt.groups] == ["quantity_mismatch", "unit_mismatch"]
    assert receipt.consignee.state == "empty"


def test_browse_displays_ns_declaration_amounts_and_flags_the_different_row(schema_engine, ns):
    declaration = customs("870")
    values = [Decimal("4801.71"), Decimal("5416.26")]
    for (_, line), value in zip(declaration[2], values, strict=True):
        line["custrecord_swc_grossamount"] = value
        line["custrecord_swc_currency"] = "US Dollar"
    save(ns, schema_engine, bundle([purchase()], [declaration]))
    service = CustomsReceiptService(schema_engine)
    _import(
        service,
        [
            row("REAL870", "01", "墨水", "个", 10, total="4801.71"),
            row("REAL870", "02", "清洗液", "个", 10, total="5416.25"),
        ],
    )
    result = service.browse(CustomsReceiptQuery()).items[0]
    assert [(g.nsLines[0].currency, g.nsLines[0].total) for g in result.groups] == [
        ("USD", "4801.71"),
        ("USD", "5416.26"),
    ]
    assert [g.totalMismatch for g in result.groups] == [False, True]
    assert [g.status for g in result.groups] == ["matched", "total_mismatch"]
    assert result.totalComparison == "different" and result.status == "different"
    assert not result.approval.autoAllowed and "有差异" in result.approval.reason
    _import(
        service,
        [
            row("REAL870", "01", "墨水", "个", 10, total="4801.71"),
            row("REAL870", "02", "清洗液", "个", 10, total="5416.26"),
        ],
    )
    fixed = service.browse(CustomsReceiptQuery()).items[0]
    assert fixed.totalComparison == "matched" and fixed.approval.autoAllowed


def test_rematch_picks_up_ns_declaration_synced_later(schema_engine, ns):
    engine = schema_engine
    service = CustomsReceiptService(engine)
    _import(
        service,
        [
            row("REAL870", "01", "墨水", "个", 10, "ACME", total=15),
            row("REAL870", "02", "清洗液", "个", 10, "ACME", total=15),
        ],
    )
    assert service.browse(CustomsReceiptQuery()).items[0].status == "ns_missing"
    save(ns, engine, bundle([purchase("200", "870")], [customs("870")]))
    assert service.rematch(CustomsRematchRequest(), "admin").rematched == 1
    receipt = service.browse(CustomsReceiptQuery()).items[0]
    assert (receipt.status, receipt.consignee.state) == ("matched", "saved")
    with pytest.raises(ApiError) as error:
        service.rematch(CustomsRematchRequest(ids=[999]), "admin")
    assert error.value.status == 404


def test_service_identity_cannot_import(schema_engine):
    service = CustomsReceiptService(schema_engine)
    with pytest.raises(ApiError) as error:
        service.import_file(CustomsImportRequest(filename="a.xlsx", content=xlsx([])), "service:sync")
    assert error.value.status == 403


# ---------- 差异类型计数、筛选与后台刷新 ----------


def _numbers(page):
    return sorted(receipt.declarationNo for receipt in page.items)


def test_counts_and_filters_split_differences_by_kind(schema_engine, ns):
    engine = schema_engine
    total_diff = customs("871")
    total_diff[2][1][1]["custrecord_swc_grossamount"] = Decimal("16")
    save(ns, engine, bundle([purchase("200", "870"), purchase("201", "871")], [customs("870"), total_diff]))
    service = CustomsReceiptService(engine)
    _import(
        service,
        [
            # REAL870：墨水数量不一致、清洗液单位不一致
            row("REAL870", "01", "墨水", "个", 9, total=15),
            row("REAL870", "02", "清洗液", "套", 10, total=15),
            # REAL871：清洗液 NS 总价 16、海关 15；另有 NS 没有的相纸（品名缺行）
            row("REAL871", "01", "墨水", "个", 10, total=15),
            row("REAL871", "02", "清洗液", "个", 10, total=15),
            row("REAL871", "03", "相纸", "千克", 1, total=5),
            row("REAL872", "01", "墨水", "个", 1),
        ],
    )
    counts = service.browse(CustomsReceiptQuery()).counts
    assert (counts.different, counts.nsMissing) == (2, 1)
    assert (counts.quantityMismatch, counts.unitMismatch, counts.totalMismatch, counts.lineMissing) == (
        1,
        1,
        1,
        1,
    )
    assert _numbers(service.browse(CustomsReceiptQuery(difference="quantity_mismatch"))) == ["REAL870"]
    assert _numbers(service.browse(CustomsReceiptQuery(difference="unit_mismatch"))) == ["REAL870"]
    assert _numbers(service.browse(CustomsReceiptQuery(difference="total_mismatch"))) == ["REAL871"]
    assert _numbers(service.browse(CustomsReceiptQuery(difference="line_missing"))) == ["REAL871"]
    # 差异类型与状态同时生效：一致 + 总价不一致为空；类型计数随查询条件变化，不受状态与类型筛选影响
    assert service.browse(CustomsReceiptQuery(status="matched", difference="total_mismatch")).total == 0
    narrowed = service.browse(CustomsReceiptQuery(declarationNo="REAL870", difference="total_mismatch"))
    assert (
        narrowed.total == 0 and narrowed.counts.quantityMismatch == 1 and narrowed.counts.totalMismatch == 0
    )


def test_background_refresh_updates_stale_saved_conclusions(schema_engine, ns):
    engine = schema_engine
    save(ns, engine, bundle([purchase("200", "870")], [customs("870")]))
    service = CustomsReceiptService(engine)
    _import(
        service,
        [
            row("REAL870", "01", "墨水", "个", 10, total=15),
            row("REAL870", "02", "清洗液", "个", 10, total=15),
        ],
    )
    assert service.browse(CustomsReceiptQuery()).counts.matched == 1

    # NS 之后修改报关行总价：列表逐行实时比对已显示差异，但保存的结论仍是导入时的“一致”
    changed = customs("870", modified="2026-09-03T10:00:00Z")
    changed[2][1][1]["custrecord_swc_grossamount"] = Decimal("16")
    save(ns, engine, bundle([purchase("200", "870")], [changed]))
    stale = service.browse(CustomsReceiptQuery())
    assert stale.items[0].status == "different" and stale.counts.matched == 1

    assert refresh_matches(engine) == 1
    fresh = service.browse(CustomsReceiptQuery())
    assert (fresh.counts.matched, fresh.counts.different, fresh.counts.totalMismatch) == (0, 1, 1)
    assert _numbers(service.browse(CustomsReceiptQuery(difference="total_mismatch"))) == ["REAL870"]
    # 结论没有变化时不重复写入
    assert refresh_matches(engine) == 0
