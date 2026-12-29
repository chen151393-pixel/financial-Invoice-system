"""任务资料中的进项发票清单：有效分配范围、文件归档及供应商合并视图。"""

from dataclasses import replace
from pathlib import Path
from urllib.parse import unquote

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.matching.public import invoice_file_scope
from backend.modules.task.dto.task_dto import TaskBoardQuery
from backend.modules.task.mapper import invoice_file_mapper
from backend.modules.task.service.invoice_file_view_service import InvoiceFileViewService
from backend.modules.task.service.supplier_task_service import SupplierTaskService
from backend.modules.task.service.task_board_service import TaskBoardService
from backend.modules.task.vo.invoice_file_vo import TaskInvoiceFile, TaskInvoiceOrder
from backend.tests.invoice_files import invoice
from backend.tests.test_matching import FLUID, INK, import_invoices, invoice_id
from backend.tests.test_matching_invoice_files import NUMBER, PDF, confirm_all, upload
from backend.tests.test_matching_invoice_files import app_services as app_services
from backend.tests.test_matching_invoice_files import engine as engine
from backend.tests.test_matching_invoice_files import files as files
from backend.tests.test_matching_invoice_files import imported as imported
from backend.tests.test_matching_invoice_files import ns as ns
from backend.tests.test_matching_invoice_files import world as world
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_task import approve, task_rows
from fastapi.testclient import TestClient
from sqlalchemy import text


def test_task_invoice_files_refresh_after_real_upload(engine, app_services, files, world, imported):
    tasks = app_services["tasks"]
    task_id = task_rows(engine)[0]["id"]
    assert tasks.detail(task_id).invoiceFiles.items == []
    assert not tasks.detail(task_id).invoiceFiles.upload.allowed
    assert tasks.detail(task_id).invoiceFiles.orders[0].orderNumber == "SUB-200"
    assert tasks.detail(task_id).invoiceFiles.orders[0].invoices == []
    assert tasks.detail(task_id).invoiceFiles.archiveStatus == "unmatched"
    assert tasks.detail(task_id).completion.reminders == []
    confirm_all(world, imported)
    before = tasks.detail(task_id)
    section = before.invoiceFiles
    assert section.summary == "0 / 1 已归档" and section.pendingCount == 1
    assert section.upload.allowed
    assert section.archiveStatus == "missing" and section.archiveStatusLabel == "待上传"
    # 提醒补传原文件，但不进入影响自动完结的缺件。
    assert before.completion.reminders == ["进项发票文件"]
    assert "进项发票文件" not in before.completion.missing
    assert "进项发票文件" in before.completion.reason
    merged = SupplierTaskService(tasks).detail(task_id)
    assert merged.completion.reminders == ["进项发票文件"]
    assert merged.completion.missing == before.completion.missing
    assert merged.completion.reason.endswith("、进项发票文件")
    assert section.items[0].invoiceNumber == NUMBER
    assert section.items[0].orderNumbers == ["SUB-200"]
    assert section.items[0].recordNumber == "CD870" and not section.items[0].uploaded
    assert section.orders[0].invoices[0].invoiceNumber == NUMBER
    uploaded = upload(files, [(f"{NUMBER}.pdf", PDF, "")])[0]
    after = tasks.detail(task_id)
    assert after.invoiceFiles.summary == "1 / 1 已归档" and after.invoiceFiles.pendingCount == 0
    assert after.invoiceFiles.archiveStatus == "ready"
    assert after.invoiceFiles.archiveStatusLabel == "已关联发票文件已齐"
    saved = after.invoiceFiles.items[0]
    assert saved.uploaded and saved.filename == f"发票_{NUMBER}.pdf"
    assert saved.archivePath == uploaded.archivePaths[0] and saved.uploadedAt
    # 文件上传只增加归档事实，不能冒充财务审核、收票或任务完结。
    assert after.task == before.task
    assert after.completion.missing == before.completion.missing
    assert after.completion.ready == before.completion.ready
    assert after.completion.reminders == [] and "进项发票文件" not in after.completion.reason
    assert SupplierTaskService(tasks).detail(task_id).completion.reminders == []


def refused(viewer, task_id, file_id):
    with pytest.raises(ApiError) as error:
        viewer.read(task_id, file_id)
    return error.value.status


def test_preview_reads_only_verified_file_of_this_task(engine, app_services, files, world, imported):
    tasks = app_services["tasks"]
    task_id = task_rows(engine)[0]["id"]
    confirm_all(world, imported)
    assert tasks.detail(task_id).invoiceFiles.items[0].fileId is None
    upload(files, [(f"{NUMBER}.pdf", PDF, "")])
    saved = tasks.detail(task_id).invoiceFiles.items[0]
    grouped = SupplierTaskService(tasks).detail(task_id).invoiceFiles.items[0]
    assert (saved.taskId, saved.fileId) == (grouped.taskId, grouped.fileId)
    file_id, path = int(saved.fileId), Path(saved.archivePath)
    viewer = InvoiceFileViewService(engine, tasks.archive, invoice_file_scope)
    assert viewer.read(int(saved.taskId), file_id) == (f"发票_{NUMBER}.pdf", "application/pdf", PDF)
    assert refused(viewer, task_id, file_id + 1) == refused(viewer, task_id + 999, file_id) == 404
    # 内容被替换、登记路径越出共享盘、文件被移走时都不返回正文
    path.write_bytes(PDF + b"x")
    assert refused(viewer, task_id, file_id) == 409
    path.write_bytes(PDF)
    outside = tasks.archive.root.parent / "outside.pdf"
    outside.write_bytes(PDF)
    change = text("UPDATE matching_invoice_files SET archive_path=:path")
    with engine.begin() as connection:
        connection.execute(change, {"path": str(outside)})
    assert refused(viewer, task_id, file_id) == 409
    with engine.begin() as connection:
        connection.execute(change, {"path": str(path)})
    path.unlink()
    assert refused(viewer, task_id, file_id) == 404
    path.write_bytes(PDF)
    # 比对取消后，原文件不再属于此任务
    with engine.begin() as connection:
        connection.execute(text("UPDATE matching_allocations SET status='cancelled'"))
    assert refused(viewer, task_id, file_id) == 404


@pytest.mark.parametrize(
    "change",
    ["verification_status='needs_review'", "verification_status='invalid'", "status='cancelled'"],
)
def test_task_invoice_files_exclude_invalid_allocations(engine, app_services, files, world, imported, change):
    confirm_all(world, imported)
    upload(files, [(f"{NUMBER}.pdf", PDF, "")])
    with engine.begin() as connection:
        connection.execute(
            text(f"UPDATE matching_allocations SET {change} WHERE invoice_id=:id"), {"id": imported}
        )
    section = app_services["tasks"].detail(task_rows(engine)[0]["id"]).invoiceFiles
    assert section.items == [] and not section.upload.allowed


def test_task_invoice_files_exclude_void_paper(engine, app_services, world, imported):
    confirm_all(world, imported)
    with engine.begin() as connection:
        connection.execute(text("UPDATE invoice_headers SET status='void' WHERE id=:id"), {"id": imported})
    assert app_services["tasks"].detail(task_rows(engine)[0]["id"]).invoiceFiles.items == []


def test_grouped_invoice_files_keep_each_declaration(ns, engine, app_services, files, world, imported):
    save(ns, engine, bundle([purchase("201", "871")], [customs("871")]))
    approve(app_services, "CD871")
    second = "26000000000000006602"
    import_invoices(world, [invoice(second, [INK, FLUID], remark="SUB-201")])
    confirm_all(world, imported)
    confirm_all(world, invoice_id(engine, second))
    upload(files, [(f"{NUMBER}.pdf", PDF, "")])
    task_id = task_rows(engine)[0]["id"]
    single = app_services["tasks"].detail(task_id).invoiceFiles
    assert {r.invoiceNumber for r in single.items} == {NUMBER}
    merged = SupplierTaskService(app_services["tasks"]).detail(task_id).invoiceFiles
    assert merged.summary == "1 / 2 已归档" and merged.pendingCount == 1
    assert merged.archiveStatus == "missing"
    assert {
        order.orderNumber: [file.invoiceNumber for file in order.invoices] for order in merged.orders
    } == {"SUB-200": [NUMBER], "SUB-201": [second]}
    assert {(r.invoiceNumber, r.recordNumber, r.uploaded) for r in merged.items} == {
        (NUMBER, "CD870", True),
        (second, "CD871", False),
    }


@pytest.mark.parametrize("group_by", ["supplier", "declaration"])
def test_board_lists_missing_invoice_file_without_changing_nodes(
    engine, app_services, files, world, imported, group_by
):
    tasks = app_services["tasks"]
    board = TaskBoardService(engine, tasks.directory, tasks)
    query = TaskBoardQuery(groupBy=group_by)
    assert board.browse(query).items[0].reminders == []
    confirm_all(world, imported)
    before = board.browse(query)
    item = before.items[0]
    assert item.reminders == ["进项发票文件"] and "进项发票文件" not in item.missing
    assert "进项发票文件" in item.steps[-1].description
    if group_by == "declaration":
        assert item.steps == tasks.detail(int(item.task.id)).steps
    # 未到待补资料节点时只列已收发票缺的文件，不提前列出回签等缺件。
    expected = [*item.missing, "进项发票文件"] if item.currentNode == "completion" else ["进项发票文件"]
    assert item.pendingMaterials == expected
    with engine.begin() as connection:
        connection.execute(text("UPDATE task_tasks SET status='documents_incomplete'"))
    waiting = board.browse(query).items[0]
    assert waiting.currentNode == "completion"
    assert waiting.pendingMaterials == [*waiting.missing, "进项发票文件"] and "回签合同" in waiting.missing
    # 已完成任务仍提醒补传，节点保持已完成。
    with engine.begin() as connection:
        connection.execute(text("UPDATE task_tasks SET status='completed'"))
    done = board.browse(TaskBoardQuery(groupBy=group_by, node="done"))
    assert done.total == 1 and done.items[0].currentNode == "done"
    assert done.items[0].pendingMaterials == ["进项发票文件"]
    assert done.items[0].steps[-1].description == "已完成"
    upload(files, [(f"{NUMBER}.pdf", PDF, "")])
    after = board.browse(TaskBoardQuery(groupBy=group_by, node="done"))
    assert after.items[0].pendingMaterials == [] and after.nodes == done.nodes


def test_same_invoice_merges_orders_but_keeps_separate_declarations():
    def row(record, order):
        return TaskInvoiceFile(
            invoiceId="1", invoiceNumber=NUMBER, recordNumber=record, orderNumbers=[order], uploaded=False
        )

    result = invoice_file_mapper.merge(
        [
            invoice_file_mapper.section([row("CD870", "SUB-200")]),
            invoice_file_mapper.section([row("CD870", "SUB-201"), row("CD871", "SUB-202")]),
        ]
    )
    assert len(result.items) == 2
    assert result.items[0].orderNumbers == ["SUB-200", "SUB-201"]
    assert result.summary == "0 / 2 已归档"


def test_task_invoice_file_http_contract(context, engine, app_services, files, world, imported):
    confirm_all(world, imported)
    task_id = task_rows(engine)[0]["id"]
    settings = replace(context.settings, subpo_archive_root=files.archive.root)
    with TestClient(create_app(settings, context.ns, engine)) as client:
        headers = {"Origin": settings.origin}
        assert (
            client.post(
                "/api/session",
                headers=headers,
                json={"username": "admin", "password": settings.admin_password},
            ).status_code
            == 200
        )
        for path in [f"/api/tasks/{task_id}", f"/api/task/supplier-tasks/{task_id}"]:
            response = client.get(path)
            assert response.status_code == 200
            section = response.json()["invoiceFiles"]
            assert section["items"][0]["invoiceNumber"] == NUMBER
            assert section["upload"]["allowed"] and section["pendingCount"] == 1
            assert section["archiveStatus"] == "missing"
            assert section["orders"][0]["orderNumber"] == "SUB-200"
            assert section["orders"][0]["invoices"][0]["invoiceNumber"] == NUMBER
        upload(files, [(f"{NUMBER}.pdf", PDF, "")])
        item = client.get(f"/api/tasks/{task_id}").json()["invoiceFiles"]["items"][0]
        url = f"/api/task/{item['taskId']}/invoice-files/{item['fileId']}/content"
        response = client.post(url, headers=headers, json={})
        assert response.status_code == 200 and response.content == PDF
        assert response.headers["content-type"] == "application/pdf"
        assert unquote(response.headers["content-disposition"]).endswith(f"''发票_{NUMBER}.pdf")
        assert response.headers["cache-control"] == "no-store"
        policy = response.headers["content-security-policy"]
        assert "frame-src blob:;" in policy and "img-src 'self' data: blob:;" in policy
        assert "script-src 'self';" in policy and "frame-ancestors 'none'" in policy
        ecommerce = {**headers, "X-Business-Line": "ecommerce"}
        assert client.post(url, headers=ecommerce, json={}).status_code == 403
        client.cookies.clear()
        assert client.post(url, headers=headers, json={}).status_code == 401


def test_purchase_order_groups_support_multiple_invoices_and_shared_invoice():
    shared = TaskInvoiceFile(
        invoiceId="1",
        invoiceNumber=NUMBER,
        recordNumber="CD870",
        orderIds=["200", "201"],
        orderNumbers=["SUB-200", "SUB-201"],
        uploaded=False,
    )
    second = TaskInvoiceFile(
        invoiceId="2",
        invoiceNumber="26000000000000006602",
        recordNumber="CD870",
        orderIds=["200"],
        orderNumbers=["SUB-200"],
        uploaded=False,
    )
    orders = [
        TaskInvoiceOrder(orderId=str(order_id), orderNumber=f"SUB-{order_id}", recordNumber="CD870")
        for order_id in [200, 201, 202]
    ]
    first_scope = invoice_file_mapper.section([shared, second], purchase_orders=orders)
    result = invoice_file_mapper.merge([first_scope, first_scope])
    assert [[file.invoiceId for file in order.invoices] for order in result.orders] == [["1", "2"], ["1"], []]
    assert result.summary == "0 / 2 已归档" and result.pendingCount == 2
