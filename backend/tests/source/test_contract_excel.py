"""现有 NS 只读接口到本地 XLS 的完整链路与金额、身份边界。"""

import json
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from backend.core.config import Settings
from backend.core.errors import ApiError
from backend.integrations.netsuite.client import NetSuite
from backend.modules.source.mapper.contract_excel_mapper import ROOT, render
from backend.modules.source.policy.contract_excel_policy import amount_upper, view
from backend.modules.source.service.contract_service import SubpoContractSource
from openpyxl import load_workbook


def workbook(content):
    return load_workbook(BytesIO(content))


def contract_context(data, export_no="EXPORT-870"):
    """独立海关回执与行级关联，不能把 NS 型号当海关型号。"""
    source = {
        "orders": [{"id": 1, "ns_internal_id": "548"}],
        "purchase_lines": [],
        "customs_lines": [],
        "links": [],
    }
    result = {"export_contract_no": export_no, "source": source, "customs_lines": [], "groups": []}
    for index, unit in enumerate(data["units"], 1):
        purchases = [row for row in data["lines"] if row["name"] == unit["name"]]
        if not purchases:
            continue
        quantity = sum((Decimal(row["quantity"]) for row in purchases), Decimal(0))
        ns_id = int(unit["id"])
        source["customs_lines"].append(
            {"id": ns_id, "declaration_name": unit["name"], "declared_quantity": quantity}
        )
        result["customs_lines"].append(
            {
                "item_no": f"{index:02}",
                "name": unit["name"],
                "specification": "",
                "quantity": quantity,
                "unit": unit["unit"],
            }
        )
        result["groups"].append(
            {
                "items": [f"{index:02}"],
                "ns_lines": [
                    {"id": ns_id, "name": unit["name"], "quantity": str(quantity), "unit": unit["unit"]}
                ],
            }
        )
        for row in purchases:
            source["purchase_lines"].append(
                {
                    "id": int(row["id"]),
                    "purchase_order_id": 1,
                    "source_line_key": row["id"],
                    "declaration_name": row["name"],
                    "declared_quantity": row["quantity"],
                    "amount": row["amount"],
                }
            )
            source["links"].append(
                {"purchase_order_id": 1, "purchase_line_id": int(row["id"]), "customs_line_id": ns_id}
            )
    return result


@pytest.fixture
def raw():
    data = {
        "ns_id": "548",
        "head": {
            "id": "548",
            "name": "SUB-1",
            "custrecord_swc_subpo_vendor": {"id": "88", "refName": "供应商<&>"},
            "custrecord_swc_subpo_baoguannum": {"id": "870", "refName": "CD870"},
            "custrecord_swc_subpo_mainpo": {"id": "200"},
            "custrecord_swc_subpo_class": {"refName": "上海绎色数码科技有限公司"},
            "custrecord_swc_subpo_so": {"refName": "销售订单 #SO-1"},
        },
        "parent": {
            "id": "200",
            "tranId": "PO-200",
            "entity": {"id": "88"},
            "currency": {"id": "1", "refName": "人民币"},
            "class": {"refName": "上海绎色数码科技有限公司"},
            "dueDate": "2026-09-19",
            "tranDate": "2026-08-13",
            "billAddress": "地址<&>",
        },
        "lines": [
            {"id": "1", "task_order_id": "548", "name": "商品甲<&>", "quantity": "2", "amount": "12"},
            {"id": "2", "task_order_id": "548", "name": "商品乙", "quantity": "3", "amount": "30"},
            {"id": "3", "task_order_id": "548", "name": "商品甲<&>", "quantity": "4", "amount": "24"},
        ],
        "units": [
            {"id": "10", "name": "商品甲<&>", "unit": "台"},
            {"id": "11", "name": "商品乙", "unit": "台"},
        ],
        "stamps": [{"id": "721", "url": "/core/media/media.nl?id=721&c=5939865"}],
    }
    data["contract_context"] = contract_context(data)
    return data


def connection(raw, *, failure=None):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.host == "5939865.app.netsuite.com":
            assert "Authorization" not in request.headers
            with ZipFile(ROOT / "subpo_contract.xlsx") as template:
                content = raw.get("image", template.read("xl/media/image1.png"))
            return httpx.Response(raw.get("image_status", 200), content=content)
        assert request.url.host == "5939865.suitetalk.api.netsuite.com"
        assert "restlet.nl" not in request.url.path
        if request.method == "GET":
            if request.url.path.endswith("/customrecord_swc_subpo"):
                return httpx.Response(200, json={"items": [{"id": "548"}], "hasMore": False})
            key = "head" if request.url.path.endswith("/customrecord_swc_subpo/548") else "parent"
            if key == "parent" and not request.url.path.endswith("/purchaseOrder/200"):
                return httpx.Response(
                    200, json=raw.get("parents", {}).get(request.url.path.rsplit("/", 1)[-1], {})
                )
            return httpx.Response(200, json=raw[key])
        assert request.method == "POST" and request.url.path.endswith("/query/v1/suiteql")
        sql = json.loads(request.content)["q"]
        assert sql.startswith("SELECT ") and ";" not in sql
        if failure:
            return httpx.Response(failure, json={"error": "isolated failure"})
        if "AS parent_state" in sql:
            items = [{"id": "548", "parent_id": None, "parent_state": "empty"}]
        elif "FROM customrecord_swc_declare_record" in sql:
            items = raw.get("declarations", [{"id": "870", "name": "CD870", "declaration_no": "REAL870"}])
        elif "FROM transaction" in sql:
            items = raw.get("parents", [])
        elif "FROM customrecord_swc_subpo_item" in sql:
            items = raw["lines"]
        elif "FROM customrecord_swc_delare_detail" in sql:
            items = raw["units"]
        elif "FROM file WHERE name=" in sql:
            items = raw["stamps"]
        else:
            pytest.fail("未知查询")
        return httpx.Response(200, json={"items": items, "hasMore": False})

    ns = NetSuite(
        Settings(
            account="5939865",
            scope=["rest_webservices"],
            record_types=["customrecord_swc_subpo", "purchaseOrder"],
        ),
        httpx.Client(transport=httpx.MockTransport(handler)),
    )
    ns.token = lambda: "test-token"
    return ns, calls


def test_existing_rest_and_suiteql_produce_template_xlsx_without_ns_writes(raw):
    ns, calls = connection(raw)
    try:
        result = SubpoContractSource(ns, lambda account, identity, number: raw["contract_context"]).download(
            "SUB-1", "供应商<&>", "CD870"
        )
        assert result["ns_id"] == "548" and result["extension"] == ".xlsx" and result["format"] == "xlsx"
        assert result["filename"] == "subpo-contract-548.xlsx" and result["content"].startswith(b"PK")
        sheet = workbook(result["content"]).active
        assert sheet["A1"].value == "上海绎色数码科技有限公司" and sheet["H3"].value == "PO-200"
        assert sheet["B5"].value == "商品甲<&>" and sheet["G22"].value == "供应商<&>"
        assert sheet["H7"].value == 66 and sheet["B7"].value == "陆拾陆元整"
        assert sheet["D8"].value == "星期六" and len(sheet._images) == 1
        assert sheet["B15"].value == "款到发货。" and "自动失效" in sheet["B16"].value
        assert len(calls) == 6
        assert not ns.settings.subpo_contract_script and not ns.settings.subpo_contract_deploy
    finally:
        ns.close()


def test_grouping_uses_decimal_original_amounts_and_all_interleaved_rows(raw):
    data = deepcopy(raw)
    data["lines"][0].update(quantity=Decimal("0.1"), amount=Decimal("0.1"))
    data["lines"][2].update(quantity=Decimal("0.2"), amount=Decimal("0.2"))
    data["contract_context"] = contract_context(data)
    result = view(data)
    assert result["itemArr"][0]["quantity"] == "0.3" and result["itemArr"][0]["amount"] == "0.30"
    assert result["itemArr"][0]["unitPrice"] == "1.00" and result["totalAmount"] == "30.30"
    assert result["itemArr"][1]["number"] == "2"


def test_rows_keep_actual_customs_order_and_fax_uses_its_own_field(raw):
    raw["contract_context"]["customs_lines"].reverse()
    raw["parent"].update(custbody333337="PHONE-ONLY", custbody333350="FAX-ONLY")
    fields = view(raw)
    assert [row["declareName"] for row in fields["itemArr"]] == ["商品乙", "商品甲<&>"]
    sheet = workbook(render(fields)).active
    assert sheet["G25"].value == "PHONE-ONLY" and sheet["G26"].value == "FAX-ONLY"


def test_other_suppliers_declaration_names_do_not_change_this_contract(raw):
    raw["units"].extend(
        [
            {"id": "12", "name": "其他供应商商品", "unit": "箱"},
            {"id": "13", "name": "其他供应商商品", "unit": "个"},
        ]
    )
    result = view(raw)
    assert len(result["itemArr"]) == 2 and result["totalAmount"] == "66.00"


@pytest.mark.parametrize(
    "field,value",
    [("quantity", None), ("amount", None), ("amount", 1.1), ("quantity", "NaN"), ("amount", "Infinity")],
)
def test_missing_or_inexact_financial_values_do_not_generate_contract(raw, field, value):
    raw["lines"][0][field] = value
    with pytest.raises(ApiError, match="数量或含税金额"):
        view(raw)


def test_untrusted_text_cannot_become_a_formula_and_row_numbers_are_distinct(raw):
    raw["lines"][0]["name"] = raw["lines"][2]["name"] = '=HYPERLINK("https://invalid","<商品>")'
    raw["units"][0]["name"] = raw["lines"][0]["name"]
    raw["contract_context"] = contract_context(raw)
    values = view(raw)
    sheet = workbook(render(values)).active
    assert sheet["B5"].value == raw["lines"][0]["name"] and sheet["B5"].data_type == "s"
    assert sheet["A5"].value == 1 and sheet["A6"].value == 2


@pytest.mark.parametrize(
    "mutation",
    [
        "head_id",
        "supplier",
        "declaration",
        "parent_supplier",
        "foreign_currency",
        "missing_currency",
        "line_parent",
        "empty_lines",
        "ambiguous_unit",
        "missing_unit",
        "bad_stamp",
        "multiple_stamp",
    ],
)
def test_identity_completeness_and_stamp_errors_never_return_a_contract(raw, mutation):
    if mutation == "head_id":
        raw["head"]["id"] = "549"
    elif mutation == "supplier":
        raw["head"]["custrecord_swc_subpo_vendor"]["refName"] = "其他供应商"
    elif mutation == "declaration":
        raw["head"]["custrecord_swc_subpo_baoguannum"]["refName"] = "CD871"
    elif mutation == "parent_supplier":
        raw["parent"]["entity"]["id"] = "89"
    elif mutation == "foreign_currency":
        raw["parent"]["currency"]["refName"] = "美元"
    elif mutation == "missing_currency":
        raw["parent"].pop("currency")
    elif mutation == "line_parent":
        raw["lines"][0]["task_order_id"] = "549"
    elif mutation == "empty_lines":
        raw["lines"] = []
    elif mutation == "ambiguous_unit":
        context = raw["contract_context"]
        context["customs_lines"].append({**context["customs_lines"][0], "item_no": "03", "unit": "箱"})
        context["groups"][0]["items"].append("03")
    elif mutation == "missing_unit":
        raw["contract_context"]["customs_lines"][0]["unit"] = ""
    elif mutation == "bad_stamp":
        raw["parent"]["class"]["refName"] = "上海毅鑫实业有限公司"
        raw["stamps"][0]["url"] = "https://other.invalid/stamp.png"
    else:
        raw["parent"]["class"]["refName"] = "上海毅鑫实业有限公司"
        raw["stamps"].append({"id": "722", "url": "/core/media/media.nl?id=722"})
    ns, calls = connection(raw)
    try:
        with pytest.raises(ApiError):
            SubpoContractSource(ns, lambda account, identity, number: raw["contract_context"]).download(
                "SUB-1", "供应商<&>", "CD870"
            )
        if mutation in {"head_id", "supplier", "declaration"}:
            assert len(calls) == 2
    finally:
        ns.close()


def test_query_failure_is_not_retried_or_replaced_by_pdf(raw):
    ns, calls = connection(raw, failure=403)
    try:
        with pytest.raises(ApiError, match="HTTP 403"):
            SubpoContractSource(ns, lambda account, identity, number: raw["contract_context"]).download(
                "SUB-1", "供应商<&>", "CD870"
            )
        assert len(calls) == 3
    finally:
        ns.close()


def test_truly_missing_parent_is_verified_with_existing_parent_reference_query(raw):
    raw["head"].pop("custrecord_swc_subpo_mainpo")
    ns, calls = connection(raw)
    try:
        with pytest.raises(ApiError, match="币种未核实"):
            SubpoContractSource(ns, lambda account, identity, number: raw["contract_context"]).download(
                "SUB-1", "供应商<&>", "CD870"
            )
        assert not any("/purchaseOrder/" in request.url.path for request in calls)
        assert any(
            "AS parent_state" in request.content.decode() for request in calls if request.method == "POST"
        )
    finally:
        ns.close()


@pytest.mark.parametrize(
    "amount,words",
    [
        ("0", "零元整"),
        ("17004", "壹万柒仟零肆元整"),
        ("66", "陆拾陆元整"),
        ("0.3", "零元叁角"),
        ("-12.56", "负壹拾贰元伍角陆分"),
        ("1000000", "壹佰万元整"),
        ("100000000", "壹亿元整"),
        ("100010001", "壹亿零壹万零壹元整"),
        ("1000000000000", "壹万亿元整"),
        ("1.05", "壹元零伍分"),
    ],
)
def test_chinese_amount_handles_zero_and_large_group_boundaries(amount, words):
    assert amount_upper(Decimal(amount)) == words
