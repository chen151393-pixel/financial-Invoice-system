"""采购合同显示号的身份范围、多个母采购以及海关出口合同号边界。"""

from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace

import pytest
from backend.core.errors import ApiError
from backend.modules.source.policy.contract_excel_policy import view
from backend.modules.source.service.contract_service import SubpoContractSource
from backend.modules.task.service import contract_context_reader as reader
from backend.tests.settlement.test_settlement_batches import seeded as seeded
from backend.tests.source.test_contract_excel import connection, workbook
from backend.tests.source.test_contract_excel import raw as raw
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import ACCOUNT
from backend.tests.test_source_storage import ns as ns


def related(raw):
    raw["parent"]["class"]["id"] = "4"
    raw["lines"][0]["item_id"] = raw["lines"][2]["item_id"] = "1270"
    raw["units"][0].update(item_id="1270", parent_id="200")
    raw["units"].extend(
        [
            {"id": "12", "name": "商品甲<&>", "item_id": "1270", "unit": "台", "parent_id": "201"},
            {"id": "13", "name": "商品甲<&>", "item_id": "1270", "unit": "台", "parent_id": "201"},
            {"id": "14", "name": "其他商品", "item_id": "1271", "unit": "台", "parent_id": "202"},
        ]
    )
    raw["parents"] = {"201": {**deepcopy(raw["parent"]), "id": "201", "tranId": "PO-201"}}


def test_multiple_parent_numbers_are_unique_and_scoped_to_contract_goods(raw):
    related(raw)
    ns, calls = connection(raw)
    received = []

    def exports(*args):
        received.append(args)
        return {**raw["contract_context"], "export_contract_no": "CUSTOMS-EXPORT-1、CUSTOMS-EXPORT-2"}

    try:
        result = SubpoContractSource(ns, exports).download("SUB-1", "供应商<&>", "CD870")
        sheet = workbook(result["content"]).active
        assert sheet["B3"].value == "CUSTOMS-EXPORT-1、CUSTOMS-EXPORT-2"
        assert sheet["H3"].value == "PO-200、PO-201"
        assert received == [("5939865", "870", "REAL870")]
        assert sum(request.url.path.endswith("/purchaseOrder/201") for request in calls) == 1
        assert not any(request.url.path.endswith("/purchaseOrder/202") for request in calls)
    finally:
        ns.close()


@pytest.mark.parametrize("change", ["other_supplier", "company", "currency", "wrong_id"])
def test_parent_identity_and_business_scope_are_checked(raw, change):
    related(raw)
    second = raw["parents"]["201"]
    if change == "other_supplier":
        second["entity"]["id"] = "89"
    elif change == "company":
        second["class"]["id"] = "5"
    elif change == "currency":
        second["currency"]["id"] = "2"
    else:
        second["id"] = "202"
    ns, _ = connection(raw)
    try:
        source = SubpoContractSource(ns, lambda *args: raw["contract_context"])
        if change == "other_supplier":
            assert (
                workbook(source.download("SUB-1", "供应商<&>", "CD870")["content"]).active["H3"].value
                == "PO-200"
            )
        else:
            with pytest.raises(ApiError):
                source.download("SUB-1", "供应商<&>", "CD870")
    finally:
        ns.close()


def test_missing_export_number_never_falls_back_to_sales_order(raw):
    raw["contract_context"].pop("export_contract_no")
    with pytest.raises(ApiError, match="出口合同号缺失"):
        view(raw)


def test_export_number_checks_identity_from_real_source_query(seeded):
    source = reader.ContractContextReader(seeded)
    with pytest.raises(ApiError, match="当前海关回执尚未完成"):
        source.read(ACCOUNT, "870", "REAL870")
    with pytest.raises(ApiError, match="账套身份不一致"):
        source.read("other-account", "870", "REAL870")
    with pytest.raises(ApiError, match="账套身份不一致"):
        source.read(ACCOUNT, "871", "REAL870")


@pytest.mark.parametrize(
    "problem",
    [
        "none",
        "missing_source",
        "duplicate_source",
        "account",
        "ns_id",
        "receipt",
        "receipt_link",
        "missing_number",
    ],
)
def test_export_number_uses_matched_current_receipt_with_source_identity(monkeypatch, problem):
    head = {"id": 9, "ns_account": "prod", "ns_internal_id": "900"}
    heads = [head]
    receipt = {"ns_declaration_id": 9, "export_contract_no": "EXPORT-1、EXPORT-2"}
    if problem == "missing_source":
        heads = []
    elif problem == "duplicate_source":
        heads.append(dict(head))
    elif problem == "account":
        head["ns_account"] = "sandbox"
    elif problem == "ns_id":
        head["ns_internal_id"] = "901"
    elif problem == "receipt":
        receipt = None
    elif problem == "receipt_link":
        receipt["ns_declaration_id"] = 10
    elif problem == "missing_number":
        receipt["export_contract_no"] = ""
    monkeypatch.setattr(reader, "declaration_refs_by_number", lambda connection, numbers: {"REAL": heads})
    monkeypatch.setattr(reader, "snapshot", lambda *args: {"declaration": head})
    monkeypatch.setattr(reader, "digest", lambda *args: "source-sha256")
    monkeypatch.setattr(reader, "contract_customs_context", lambda *args, **kwargs: receipt)
    source = reader.ContractContextReader(SimpleNamespace(connect=lambda: nullcontext(object())))
    if problem == "none":
        assert source.read("prod", "900", "REAL")["export_contract_no"] == "EXPORT-1、EXPORT-2"
    else:
        with pytest.raises(ApiError):
            source.read("prod", "900", "REAL")
