"""海关行口径的合并、拆分、供应商隔离、金额守恒及北京时间落款日期。"""

import json
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

import pytest
from backend.core.errors import ApiError
from backend.modules.source.mapper.contract_excel_mapper import ROOT
from backend.modules.source.policy import contract_excel_policy as policy
from backend.modules.source.service.contract_service import SubpoContractSource
from backend.tests.source.test_contract_excel import connection, contract_context, workbook
from backend.tests.source.test_contract_excel import raw as raw
from PIL import Image


def configure(raw, rows):
    raw["lines"] = [
        {"id": str(index), "name": name, "quantity": quantity, "amount": amount}
        for index, (name, quantity, amount) in enumerate(rows, 1)
    ]
    raw["units"] = [
        {"id": str(10 + index), "name": name, "unit": "张"}
        for index, name in enumerate(dict.fromkeys(row[0] for row in rows))
    ]
    raw["contract_context"] = contract_context(raw)
    return raw["contract_context"]


def f199(raw):
    context = configure(
        raw,
        [
            ("PP合成纸", "10000", "2500"),
            ("PP合成纸", "20000", "7200"),
            ("PP合成纸", "20000", "9200"),
            ("PP合成纸", "20", "4499"),
            ("PP合成纸", "10000", "12000"),
            ("PP合成纸", "10000", "12000"),
        ],
    )
    context["customs_lines"][0].update(quantity="70000", specification="海关纸张规格")
    context["customs_lines"].append(
        {"item_no": "02", "name": "PP合成纸", "quantity": "20", "unit": "卷", "specification": ""}
    )
    context["groups"][0]["ns_lines"][0]["quantity"] = "70000"
    context["groups"].append(
        {"items": ["02"], "ns_lines": [{"id": 11, "name": "PP合成纸", "quantity": "20", "unit": "卷"}]}
    )
    context["source"]["customs_lines"][0]["declared_quantity"] = "70000"
    context["source"]["customs_lines"].append(
        {"id": 11, "declaration_name": "PP合成纸", "declared_quantity": "20"}
    )
    context["source"]["links"][3]["customs_line_id"] = 11
    return context


def test_f199_six_purchase_lines_become_two_customs_rows_without_repricing_total(raw):
    f199(raw)
    raw["units"][0]["specification"] = "禁止使用的 NS 型号"
    before = deepcopy(raw)
    fields = policy.view(raw, generation_day=date(2026, 12, 7))
    assert fields["totalAmount"] == "47399.00"
    rows = fields["itemArr"]
    assert [(row["quantity"], row["unit"], row["unitPrice"], row["amount"]) for row in rows] == [
        ("70000", "张", "0.61", "42900.00"),
        ("20", "卷", "224.95", "4499.00"),
    ]
    assert [row["specification"] for row in rows] == ["海关纸张规格", ""]
    assert Decimal(rows[0]["quantity"]) * Decimal(rows[0]["unitPrice"]) != Decimal(rows[0]["amount"])
    assert raw == before


@pytest.mark.parametrize("company", list(policy.STAMPS))
def test_f199_readonly_download_keeps_customs_rows_company_stamp_and_native_style(raw, monkeypatch, company):
    class Clock:
        @staticmethod
        def now(tz):
            return datetime(2026, 12, 8, 12, tzinfo=tz)

    monkeypatch.setattr(policy, "datetime", Clock)
    f199(raw)
    raw["head"]["name"] = "YE-JX20260724-F199-1"
    raw["parent"]["class"]["refName"] = company
    for line in raw["lines"]:
        line["task_order_id"] = raw["ns_id"]
    stamp = BytesIO()
    Image.new("RGB", (300, 180), "red").save(stamp, format="PNG")
    raw["image"] = stamp.getvalue()
    ns, calls = connection(raw)
    try:
        result = SubpoContractSource(ns, lambda *args: raw["contract_context"]).download(
            raw["head"]["name"], "供应商<&>", "CD870"
        )
    finally:
        ns.close()
    sheet = workbook(result["content"]).active
    assert sheet["A1"].value == company
    assert [
        (sheet[f"E{row}"].value, sheet[f"F{row}"].value, sheet[f"G{row}"].value, sheet[f"H{row}"].value)
        for row in (5, 6)
    ] == [(70000, "张", 0.61, 42900), (20, "卷", 224.95, 4499)]
    assert sheet["H7"].value == 47399
    assert sheet["B28"].value == sheet["G28"].value == "2026-12-08"
    assert len(sheet._images) == 1
    with ZipFile(BytesIO(result["content"])) as package, ZipFile(ROOT / "subpo_contract.xlsx") as template:
        assert package.read("xl/styles.xml") == template.read("xl/styles.xml")
        expected = (
            template.read("xl/media/image1.png") if company == "上海绎色数码科技有限公司" else raw["image"]
        )
        assert package.read("xl/media/image1.png") == expected
    assert all(request.method == "GET" or request.url.path.endswith("/query/v1/suiteql") for request in calls)
    stamp_queries = [
        json.loads(request.content)["q"]
        for request in calls
        if request.method == "POST" and "FROM file WHERE name=" in json.loads(request.content)["q"]
    ]
    if company == "上海绎色数码科技有限公司":
        assert stamp_queries == []
    else:
        assert len(stamp_queries) == 1 and policy.STAMPS[company] in stamp_queries[0]


def test_same_name_and_unit_in_different_customs_rows_are_not_merged(raw):
    context = configure(raw, [("同名", "1", "3"), ("同名", "2", "10")])
    context["customs_lines"][0]["quantity"] = "1"
    context["customs_lines"].append({**context["customs_lines"][0], "item_no": "02", "quantity": "2"})
    context["groups"][0]["ns_lines"][0]["quantity"] = "1"
    context["groups"].append(
        {"items": ["02"], "ns_lines": [{"id": 11, "name": "同名", "quantity": "2", "unit": "张"}]}
    )
    context["source"]["customs_lines"][0]["declared_quantity"] = "1"
    context["source"]["customs_lines"].append(
        {"id": 11, "declaration_name": "同名", "declared_quantity": "2"}
    )
    context["source"]["links"][1]["customs_line_id"] = 11
    assert [row["amount"] for row in policy.view(raw)["itemArr"]] == ["3.00", "10.00"]


def test_p235_keeps_case_and_actual_customs_order(raw):
    context = configure(raw, [("PVC膜", "4488", "17904.96"), ("pvc膜", "360", "2679.12")])
    context["customs_lines"].reverse()
    assert [(row["declareName"], row["unitPrice"]) for row in policy.view(raw)["itemArr"]] == [
        ("pvc膜", "7.44"),
        ("PVC膜", "3.99"),
    ]


def test_p237_uses_customs_quantity_and_unit_instead_of_purchase_rolls(raw):
    context = configure(raw, [("PP合成纸", "480", "2476.8"), ("PP合成纸", "180", "954")])
    context["customs_lines"][0].update(quantity="455.596", unit="平方米", specification="海关规格")
    context["source"]["customs_lines"][0]["declared_quantity"] = "455.596"
    context["groups"][0]["ns_lines"][0].update(quantity="455.596", unit="平方米")
    row = policy.view(raw)["itemArr"][0]
    assert (row["quantity"], row["unit"], row["unitPrice"], row["amount"]) == (
        "455.596",
        "平方米",
        "7.53",
        "3430.80",
    )


def test_one_ns_line_split_into_customs_rows_uses_quantity_ratio_and_preserves_cents(raw):
    context = configure(raw, [("同名", "3", "10")])
    context["customs_lines"][0].update(quantity="1", specification="第一项规格")
    context["customs_lines"].append(
        {**context["customs_lines"][0], "item_no": "02", "quantity": "2", "specification": "第二项规格"}
    )
    context["groups"][0]["items"].append("02")
    fields = policy.view(raw)
    assert [row["amount"] for row in fields["itemArr"]] == ["3.33", "6.67"]
    assert [row["specification"] for row in fields["itemArr"]] == ["第一项规格", "第二项规格"]
    assert fields["totalAmount"] == "10.00"


@pytest.mark.parametrize(
    "failure",
    [
        "missing_link",
        "other_order",
        "stale_amount",
        "stale_match",
        "duplicate_item",
        "zero_quantity",
        "missing_context",
    ],
)
def test_ambiguous_or_stale_sources_never_guess_or_duplicate_contract_amount(raw, failure):
    context = f199(raw)
    if failure == "missing_link":
        context["source"]["links"].pop()
    elif failure == "other_order":
        context["source"]["links"].append(
            {"purchase_order_id": 2, "purchase_line_id": 99, "customs_line_id": 10}
        )
    elif failure == "stale_amount":
        raw["lines"][0]["amount"] = "9999"
    elif failure == "stale_match":
        context["groups"][0]["ns_lines"][0]["quantity"] = "69999"
    elif failure == "duplicate_item":
        context["customs_lines"].append(dict(context["customs_lines"][0]))
    elif failure == "zero_quantity":
        context["customs_lines"][0]["quantity"] = "0"
    else:
        raw["contract_context"] = {"export_contract_no": "EXPORT"}
    with pytest.raises(ApiError):
        policy.view(raw)


def test_date_uses_beijing_generation_day_and_due_date_still_comes_from_parent(raw, monkeypatch):
    class Clock:
        @staticmethod
        def now(tz):
            return datetime.fromisoformat("2026-12-06T16:01:00+00:00").astimezone(tz)

    monkeypatch.setattr(policy, "datetime", Clock)
    raw["parent"].update(tranDate="不是合法日期", dueDate="2026-09-26")
    fields = policy.view(raw)
    assert (fields["trandate"], fields["duedate"], fields["week"]) == ("2026-12-07", "2026-09-26", "星期六")
    raw["parent"]["dueDate"] = None
    assert policy.view(raw)["duedate"] == policy.view(raw)["week"] == ""


def test_purchase_line_can_split_across_exclusive_ns_rows_with_quantity_evidence(raw):
    context = configure(raw, [("同名", "3", "10")])
    context["source"]["customs_lines"][0]["declared_quantity"] = "1"
    context["source"]["customs_lines"].append(
        {"id": 11, "declaration_name": "同名", "declared_quantity": "2"}
    )
    context["source"]["links"].append({"purchase_order_id": 1, "purchase_line_id": 1, "customs_line_id": 11})
    context["customs_lines"][0]["quantity"] = "1"
    context["customs_lines"].append({**context["customs_lines"][0], "item_no": "02", "quantity": "2"})
    context["groups"][0]["ns_lines"][0]["quantity"] = "1"
    context["groups"].append(
        {"items": ["02"], "ns_lines": [{"id": 11, "name": "同名", "quantity": "2", "unit": "张"}]}
    )
    assert [item["amount"] for item in policy.view(raw)["itemArr"]] == ["3.33", "6.67"]
    context["source"]["links"].append({"purchase_order_id": 1, "purchase_line_id": 2, "customs_line_id": 10})
    with pytest.raises(ApiError, match="未关联来源"):
        policy.view(raw)


def test_ambiguous_many_to_many_group_does_not_choose_a_price(raw):
    context = configure(raw, [("同名", "3", "10")])
    context["source"]["customs_lines"].append(
        {"id": 11, "declaration_name": "同名", "declared_quantity": "2"}
    )
    context["groups"][0]["ns_lines"].append({"id": 11, "name": "同名", "quantity": "2", "unit": "张"})
    context["customs_lines"].append({**context["customs_lines"][0], "item_no": "02", "quantity": "2"})
    context["groups"][0]["items"].append("02")
    with pytest.raises(ApiError, match="明确对应"):
        policy.view(raw)


def test_partially_missing_customs_mapping_cannot_charge_all_money_to_remaining_row(raw):
    context = configure(raw, [("同名", "3", "10")])
    context["source"]["links"].append({"purchase_order_id": 1, "purchase_line_id": 1, "customs_line_id": 999})
    with pytest.raises(ApiError, match="明确对应"):
        policy.view(raw)


@pytest.mark.parametrize("field", ["supplier_name", "company_name"])
def test_supplier_and_company_must_still_match_synced_scope(raw, field):
    raw["contract_context"]["source"]["orders"][0][field] = "其他供应商或公司"
    with pytest.raises(ApiError, match="抬头与当前已同步依据不同"):
        policy.view(raw)
