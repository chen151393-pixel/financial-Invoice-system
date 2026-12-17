"""采购合同印章配置、权限、版本冲突和实际 Excel 嵌入。"""

from base64 import b64encode
from io import BytesIO
from zipfile import ZipFile

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.source.dto.contract_stamp_dto import SaveContractStamp
from backend.modules.source.service.contract_service import SubpoContractSource
from backend.modules.source.service.contract_stamp_service import ContractStampService
from backend.modules.task.dao import task_dao, task_line_dao
from backend.modules.task.service.ecommerce_contract_context_reader import generate_contracts
from backend.tests.review.test_ecommerce_supplier_orders import OTHER_BUYER_TITLE, approve_two
from backend.tests.source.test_contract_excel import connection, workbook
from backend.tests.source.test_contract_excel import raw as raw
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import rows
from backend.tests.test_task import FakeWecom
from fastapi.testclient import TestClient
from PIL import Image

FIRST = "上海毅烁供应链管理有限公司"
IMAGE = "xl/media/image1.png"


def png(color):
    output = BytesIO()
    Image.new("RGBA", (36, 28), color).save(output, "PNG")
    return output.getvalue()


def body(title, content, revision=0):
    return SaveContractStamp(title=title, content=b64encode(content).decode(), revision=revision)


def test_ecommerce_uses_each_buyer_stamp_and_unconfigured_file_has_no_template_stamp(schema_engine):
    approve_two(schema_engine, other_title=True)
    # 直接取该隔离场景的采购单 ID，避免依赖派生单号或供应商 ID。
    ids = [row["id"] for row in rows(schema_engine, "SELECT id FROM source_purchase_orders")]
    task_ids = [row["id"] for row in rows(schema_engine, "SELECT id FROM task_tasks")]
    service = ContractStampService(schema_engine, lambda _: None)
    first, second = png((240, 0, 0, 255)), png((200, 0, 0, 255))
    assert service.save(body(FIRST, first), "admin").revision == 1
    with schema_engine.connect() as conn:
        tasks = task_dao.by_ids(conn, task_ids)
        lines = task_line_dao.by_tasks(conn, task_ids)
        generated = generate_contracts(conn, ids, tasks, lines)
    buyers = set()
    for file in generated.values():
        name = workbook(file["content"]).active["A1"].value
        buyers.add(name)
        with ZipFile(BytesIO(file["content"])) as book:
            if name == FIRST:
                assert file["has_stamp"] and book.read(IMAGE) == first
            else:
                assert name == OTHER_BUYER_TITLE and not file["has_stamp"]
                assert IMAGE not in book.namelist()
                assert b"<drawing" not in book.read("xl/worksheets/sheet1.xml")
    assert buyers == {FIRST, OTHER_BUYER_TITLE}
    old = {order_id: file["sha256"] for order_id, file in generated.items() if not file["has_stamp"]}
    service.save(body(OTHER_BUYER_TITLE, second), "admin")
    with schema_engine.connect() as conn:
        generated = generate_contracts(conn, ids, tasks, lines)
    for order_id, digest in old.items():
        file = generated[order_id]
        with ZipFile(BytesIO(file["content"])) as book:
            assert file["has_stamp"] and book.read(IMAGE) == second
        assert file["sha256"] != digest


def test_upload_is_admin_only_versioned_and_rejects_invalid_image(schema_engine):
    def require_admin(actor):
        if actor != "admin":
            raise ApiError(403, "需要管理员权限")

    service = ContractStampService(schema_engine, require_admin)
    first, second = png((240, 0, 0, 255)), png((200, 0, 0, 255))
    for actor in ("buyer", "service:feishu"):
        with pytest.raises(ApiError, match="管理员"):
            service.save(body(FIRST, first), actor)
        with pytest.raises(ApiError, match="管理员"):
            service.preview(FIRST, actor)
    assert not service.browse("admin").items
    with pytest.raises(ApiError, match="无法读取"):
        service.save(body(FIRST, b"\x89PNG\r\n\x1a\n"), "admin")
    assert service.save(body(f" {FIRST} ", first), "admin").revision == 1
    with pytest.raises(ApiError, match="已变化"):
        service.save(body(FIRST, second), "admin")
    assert service.preview(FIRST, "admin") == first
    assert service.save(body(FIRST, second, 1), "admin").revision == 2
    assert service.preview(FIRST, "admin") == second


def test_trade_takes_configured_stamp_for_exact_buyer(raw):
    raw["parent"]["class"]["refName"] = FIRST
    expected = png((220, 0, 0, 255))
    requested = []

    def stamp(title):
        requested.append(title)
        return expected

    ns, _ = connection(raw)
    try:
        result = SubpoContractSource(ns, lambda *args: raw["contract_context"], stamp).download(
            "SUB-1", "供应商<&>", "CD870"
        )
    finally:
        ns.close()
    assert requested == [FIRST]
    with ZipFile(BytesIO(result["content"])) as book:
        assert book.read(IMAGE) == expected


def test_stamp_api_authentication_save_and_image(context):
    app = create_app(context.settings, context.ns, context.engine, wecom=FakeWecom())
    path = "/api/source/contract-stamps"
    content = png((240, 0, 0, 255))
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        assert client.get(f"{path}/image", params={"title": FIRST}).status_code == 401
        client.headers["Origin"] = context.settings.origin
        login = client.post(
            "/api/session", json={"username": "admin", "password": context.settings.admin_password}
        )
        assert login.status_code == 200
        assert client.post(path, json=body(FIRST, content).model_dump()).status_code == 200
        assert client.get(path).json()["items"][0]["title"] == FIRST
        image = client.get(f"{path}/image", params={"title": FIRST})
        assert image.content == content
        assert "no-store" in image.headers["cache-control"]
        assert image.headers["content-type"] == "image/png"
