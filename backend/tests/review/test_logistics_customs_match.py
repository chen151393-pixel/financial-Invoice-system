"""电商（物流来源）报关比对：明细映射、比对结论与来源不唯一处理。"""

import json
from decimal import Decimal

from backend.modules.review.policy.customs_match_policy import compare_logistics
from backend.modules.review.service.customs_receipt_service import _match_values
from backend.modules.source.service.logistics_declaration_reader import declarations_by_ids
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import text

SCOPE = "merged:test-scope"


def snapshot(rows):
    return {
        "rows": rows,
        "containerNo": "1836",
        "declarationNo": "223120260005227144",
        "customsTitle": "上海毅烁供应链管理有限公司",
    }


def row(sequence, name, unit, quantity, total, currency="USD"):
    return {
        "sequence": str(sequence),
        "declarationName": name,
        "declarationUnit": unit,
        "quantity": quantity,
        "unitPrice": "1",
        "totalAmount": total,
        "currency": currency,
        "hsCode": "9506911900",
    }


def source(head_id=1, record_no="1836", rows=None):
    values = rows or [row(1, "哑铃", "套", "300.0000000000", "2832.9000000000")]
    return {
        "id": head_id,
        "recordNo": record_no,
        "declarationNo": "223120260005227144",
        "containerNo": record_no,
        "title": "上海毅烁供应链管理有限公司",
        "versionId": "v1",
        "contentSha256": "a" * 64,
        "lines": [
            {
                "id": index,
                "line_no": str(values["sequence"]),
                "item_code": values["hsCode"],
                "name": values["declarationName"],
                "specification": "",
                "quantity": Decimal(values["quantity"]),
                "unit": values["declarationUnit"],
                "currency": values["currency"],
                "amount": Decimal(values["totalAmount"]),
            }
            for index, values in enumerate(values, start=1)
        ],
    }


def item(no, name, quantity, unit, total=None, currency="USD"):
    values = {"item_no": no, "name": name, "deal_quantity": Decimal(quantity), "deal_unit": unit}
    if total is not None:
        values.update({"deal_total": Decimal(total), "currency": currency})
    return values


# ---------- 比对结论 ----------


def test_matching_source_and_receipt_are_consistent():
    status, identity, result = compare_logistics(
        [source()], [item("01", "哑铃", "300", "套", "2832.90")]
    )
    assert (status, identity) == ("matched", None)
    assert [group["status"] for group in result["groups"]] == ["matched"]
    assert result["sourceRecordNo"] == "1836"
    assert result["sourceLineCount"] == 1


def test_quantity_difference_is_reported_without_guessing():
    status, _, result = compare_logistics(
        [source()], [item("01", "哑铃", "299", "套", "2832.90")]
    )
    assert status == "different"
    assert result["groups"][0]["status"] == "quantity_mismatch"


def test_same_name_with_other_unit_is_unit_mismatch():
    status, _, result = compare_logistics(
        [source()], [item("01", "哑铃", "300", "个", "2832.90")]
    )
    assert status == "different"
    assert result["groups"][0]["status"] == "unit_mismatch"


def test_total_difference_keeps_quantity_consistent():
    status, _, result = compare_logistics(
        [source()], [item("01", "哑铃", "300", "套", "2800.00")]
    )
    assert status == "different"
    assert result["groups"][0]["status"] == "total_mismatch"


def test_receipt_line_missing_in_source_is_reported():
    status, _, result = compare_logistics(
        [source()],
        [item("01", "哑铃", "300", "套", "2832.90"), item("02", "帐篷", "10", "件", "127.45")],
    )
    assert status == "different"
    assert {group["status"] for group in result["groups"]} == {"matched", "missing_in_ns"}


def test_missing_source_does_not_fall_back_to_ns_wording():
    status, identity, result = compare_logistics([], [item("01", "哑铃", "300", "套")])
    assert (status, identity) == ("ns_missing", None)
    assert "物流来源" in result["note"]
    assert result["groups"] == []


def test_duplicate_sources_are_not_chosen_automatically():
    status, identity, result = compare_logistics(
        [source(1, "1836"), source(2, "1837")], [item("01", "哑铃", "300", "套")]
    )
    assert (status, identity) == ("ns_duplicate", None)
    assert "2 份资料" in result["note"]


# ---------- 回执结论落库口径 ----------


def test_match_values_uses_logistics_lines_instead_of_ns():
    logistics = {7: source(7)}
    origin = {
        "sourceSystem": "logistics",
        "businessLine": "ecommerce",
        "sourceLabel": "物流系统",
        "sourceId": 7,
        "sourceReason": "",
    }
    match = _match_values(
        {},
        "223120260005227144",
        [item("01", "哑铃", "300", "套", "2832.90")],
        now=None,
        origin=origin,
        logistics=logistics,
    )
    assert match["match_status"] == "matched"
    assert match["ns_declaration_id"] is None
    assert match["match_result"]["businessLine"] == "ecommerce"
    assert match["match_result"]["sourceRecordNo"] == "1836"


def test_match_values_without_reader_keeps_source_unresolved():
    origin = {
        "sourceSystem": "logistics",
        "businessLine": "ecommerce",
        "sourceLabel": "物流系统",
        "sourceId": 7,
        "sourceReason": "",
    }
    match = _match_values({}, "223120260005227144", [item("01", "哑铃", "300", "套")], None, origin, {})
    assert match["match_status"] == "ns_missing"
    assert match["ns_declaration_id"] is None


# ---------- 明细读取 ----------


def insert_source(connection, head_id, scope=SCOPE, rows=None, declaration_no="223120260005227144"):
    connection.execute(
        text(
            """
            insert into source_logistics_declarations
                (id, scope_key, protocol, external_id, version_id, content_sha256,
                 basis_version_id, basis_sha256, container_no,
                 declaration_no, customs_title, is_active, review_required, last_job_id, revision, snapshot)
            values
                (:id, :scope, 'customs-final-v2', :external, 'v1', :sha, 'v1', :sha, '1836',
                 :number, '上海毅烁供应链管理有限公司', 1, 0, 1, 1, :snapshot)
            """
        ),
        {
            "id": head_id,
            "scope": scope,
            "external": f"ext-{head_id}",
            "sha": "b" * 64,
            "number": declaration_no,
            "snapshot": json.dumps(
                snapshot(rows or [row(1, "哑铃", "套", "300.0000000000", "2832.9000000000")]),
                ensure_ascii=False,
            ),
        },
    )


def test_reader_maps_snapshot_rows_to_comparison_lines(schema_engine):
    with schema_engine.begin() as connection:
        insert_source(
            connection,
            11,
            rows=[
                row(1, "哑铃", "套", "300.0000000000", "2832.9000000000"),
                row(2, "帐篷", "件", "1886.0000000000", "24037.0700000000"),
            ],
        )
        sources = declarations_by_ids(connection, [11], logistics_scope=SCOPE)
    assert list(sources) == [11]
    lines = sources[11]["lines"]
    assert [(line["line_no"], line["name"], line["unit"]) for line in lines] == [
        ("1", "哑铃", "套"),
        ("2", "帐篷", "件"),
    ]
    assert lines[1]["quantity"] == Decimal("1886.0000000000")
    assert lines[1]["amount"] == Decimal("24037.0700000000")
    assert lines[1]["currency"] == "USD"
    assert sources[11]["recordNo"] == "1836"


def test_reader_ignores_other_environment_and_inactive_sources(schema_engine):
    with schema_engine.begin() as connection:
        insert_source(connection, 12, scope="merged:other")
        sources = declarations_by_ids(connection, [12], logistics_scope=SCOPE)
    assert sources == {}
