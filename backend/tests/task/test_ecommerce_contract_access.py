"""以真实审核链路验证合同下载、预览和供应商范围，所有数据在隔离测试库。"""

import hashlib
from base64 import b64encode
from collections import defaultdict
from io import BytesIO
from zipfile import ZipFile

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.mapper import contract_excel_mapper, contract_preview_mapper
from backend.modules.source.service.contract_stamp_service import ContractStampService
from backend.modules.task.dto.ecommerce_contract_dto import ContractDownload, ContractScope
from backend.modules.task.dto.task_dto import TaskBoardQuery
from backend.modules.task.service.ecommerce_contract_service import EcommerceContractService
from backend.tests.review.test_ecommerce_supplier_orders import approve_two
from backend.tests.source.test_purchase_contract_stamps import body, png
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_task import FakeWecom
from fastapi.testclient import TestClient
from sqlalchemy import update


@pytest.fixture
def case(schema_engine):
    board, groups = approve_two(schema_engine, same_container=True)
    items = board.browse(TaskBoardQuery(groupBy="supplier", businessLine="ecommerce")).items
    anchor, other = (int(item.task.id) for item in items)
    detail = groups.detail(anchor)
    assert detail.contractAccess.allowed
    scope = ContractScope(grouped=True, scopeRevision=detail.scopeRevision)
    return EcommerceContractService(schema_engine), anchor, scope, detail, groups.detail(other)


def test_preview_and_archive_match_generated_workbooks(case):
    service, anchor, scope, detail, _ = case
    filename, archive = service.archive(anchor, scope)
    assert filename.endswith(".zip")
    with ZipFile(BytesIO(archive)) as book:
        assert sorted(book.namelist()) == sorted(detail.notification.attachments)
        for row in detail.contractRows:
            order_id = int(row.orderId)
            preview = service.preview(anchor, order_id, scope)
            assert row.filename == preview.filename
            assert row.filename.startswith("1836_") and row.filename.endswith(".xlsx")
            assert preview.rows[0][0].colSpan == 8
            assert [cell.text for cell in preview.rows[2][1:]] == [
                "YEX260827",
                "订单编号：",
                "PO20261211",
                "签订日期：",
                "2026-12-11",
            ]
            assert [cell.text for cell in preview.rows[4]][4:] == [
                row.quantity,
                row.unit,
                row.unitPrice,
                row.amount,
            ]
            assert preview.rows[5][-1].text == row.amount
            assert [cell.text for cell in preview.rows[6]][:3] == ["交货期", "2027-01-11", "星期一"]
            assert preview.rows[14][0].rowSpan == 5
            assert preview.rows[20][-1].text == detail.task.supplier
            assert preview.rows[21][1].colSpan == 4
            assert preview.rows[22][1].text == "陈慧莉"
            assert preview.rows[23][1].text == "15121103364"
            assert preview.rows[26][1].text == preview.rows[26][-1].text == "2026-12-11"
            body = ContractDownload(**scope.model_dump(), previewSha256=preview.sha256)
            name, content = service.download(anchor, order_id, body)
            assert name == preview.filename
            assert hashlib.sha256(content).hexdigest() == preview.sha256
            (path,) = [f for f in book.namelist() if row.orderNumber in f]
            assert book.read(path) == content


def test_preview_returns_the_stamp_embedded_in_the_download(case, schema_engine):
    service, anchor, scope, detail, _ = case
    order_id = int(detail.contractRows[0].orderId)
    plain = service.preview(anchor, order_id, scope)
    assert not plain.hasStamp and plain.stamp is None
    title = plain.rows[0][0].text
    ContractStampService(schema_engine, lambda _: None).save(body(title, png((240, 0, 0, 255))), "admin")
    preview = service.preview(anchor, order_id, scope)
    _, content = service.download(
        anchor, order_id, ContractDownload(**scope.model_dump(), previewSha256=preview.sha256)
    )
    with ZipFile(BytesIO(content)) as book:
        embedded = book.read("xl/media/image1.png")
    assert preview.hasStamp and preview.rows == plain.rows
    stamp = preview.stamp
    assert stamp.image == "data:image/png;base64," + b64encode(embedded).decode()
    # 锚点落在需方签署栏的公司名称上，按原图 36:28 比例、不超出底板签章范围（231×178 像素）。
    signature = preview.rows[stamp.row]
    assert [cell.text for cell in signature[: stamp.cell + 1]] == ["需方：", title]
    assert stamp.width / stamp.height == pytest.approx(36 / 28, abs=0.02)
    assert 0 < stamp.width <= 231 and 0 < stamp.height <= 178


def test_stamp_follows_signature_when_lines_are_added():
    item = {
        "number": 1,
        "declareName": "健身器材",
        "specification": "",
        "packaging": "",
        "quantity": "1",
        "unit": "件",
        "unitPrice": "1.00",
        "amount": "1.00",
    }
    view = defaultdict(str, company="测试需方", totalAmount="3.00")
    for count in (1, 3):
        view["itemArr"] = [item] * count
        content = contract_excel_mapper.render(view, png((240, 0, 0, 255)), ecommerce=True)
        result = contract_preview_mapper.preview(content)
        stamp = result["stamp"]
        assert stamp["row"] == 19 + count
        assert result["rows"][stamp["row"]][stamp["cell"]]["text"] == "测试需方"


def test_reject_foreign_order_stale_scope_and_preview(case):
    service, anchor, scope, detail, other = case
    with pytest.raises(ApiError, match="找不到"):
        service.preview(anchor, int(other.contractRows[0].orderId), scope)
    with pytest.raises(ApiError, match="找不到"):
        service.download(anchor, int(detail.contractRows[1].orderId), ContractDownload())
    for token in ("", "0" * 64):
        with pytest.raises(ApiError, match="范围已变化"):
            service.archive(anchor, ContractScope(grouped=True, scopeRevision=token))
    order_id = int(detail.contractRows[0].orderId)
    with pytest.raises(ApiError, match="重新预览"):
        service.download(anchor, order_id, ContractDownload(previewSha256="0" * 64))


def test_changed_member_blocks_whole_archive(case, schema_engine):
    service, anchor, scope, _, _ = case
    with schema_engine.begin() as connection:
        connection.execute(
            update(logistics_declarations).where(logistics_declarations.c.id == 2).values(is_active=False)
        )
    with pytest.raises(ApiError, match="依据已变化"):
        service.archive(anchor, scope)


def test_contract_api_requires_login_and_returns_binary(context):
    board, groups = approve_two(context.engine)
    anchor = int(board.browse(TaskBoardQuery(groupBy="supplier", businessLine="ecommerce")).items[0].task.id)
    detail = groups.detail(anchor)
    body = {"grouped": True, "scopeRevision": detail.scopeRevision}
    root = f"/api/task/{anchor}/contracts"
    path = f"{root}/{detail.contractRows[0].orderId}"
    app = create_app(context.settings, context.ns, context.engine, wecom=FakeWecom())
    with TestClient(app) as client:
        assert client.post(f"{path}/preview", json=body).status_code == 401
        assert client.post(f"{path}/download", json=body).status_code == 401
        assert client.post(f"{root}/archive", json=body).status_code == 401
        client.headers["Origin"] = context.settings.origin
        login = client.post(
            "/api/session", json={"username": "admin", "password": context.settings.admin_password}
        )
        assert login.status_code == 200
        preview = client.post(f"{path}/preview", json=body)
        assert preview.status_code == 200
        digest = preview.json()["sha256"]
        download = client.post(f"{path}/download", json={**body, "previewSha256": digest})
        assert download.status_code == 200
        assert download.headers["cache-control"] == "no-store"
        assert "filename*=UTF-8''" in download.headers["content-disposition"]
        assert hashlib.sha256(download.content).hexdigest() == digest
        archive = client.post(f"{root}/archive", json=body)
        assert archive.headers["content-type"] == "application/zip"
        with ZipFile(BytesIO(archive.content)) as book:
            assert len(book.namelist()) == 2
