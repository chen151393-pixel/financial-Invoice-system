"""隔离库与临时目录验证双审、发票比对和电商资料归档。"""

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from backend.core.errors import ApiError
from backend.integrations.contract_archive import ContractArchive, ecommerce_folder
from backend.modules.matching.dto.invoice_file_dto import InvoiceFileUpload
from backend.modules.matching.public import invoice_file_scope
from backend.modules.matching.service.invoice_file_service import InvoiceFileService
from backend.modules.source.public import SourceDirectory
from backend.modules.task.dto.signed_contract_dto import SignedContractRevoke
from backend.modules.task.dto.upload_scope_dto import TaskUploadScope
from backend.modules.task.service.invoice_file_view_service import InvoiceFileViewService
from backend.modules.task.service.signed_contract_revoke_service import SignedContractRevokeService
from backend.modules.task.service.signed_contract_service import SignedContractService
from backend.modules.task.service.supplier_task_service import SupplierTaskService
from backend.modules.task.service.task_service import TaskService
from backend.tests.review.test_ecommerce_basis import engine as engine
from backend.tests.review.test_ecommerce_basis import import_ticket
from backend.tests.review.test_ecommerce_task_recovery import NUMBER, approve_finance, setup_case
from backend.tests.review.test_logistics_customs_match import SCOPE
from backend.tests.test_matching import confirm_group
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_task import USER
from sqlalchemy import text

PDF = b"%PDF-1.4 signed"
TICKET = "26000000000000008361"


def test_ecommerce_files_share_one_directory(engine, world, tmp_path):
    _, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    target = import_ticket(engine, world)
    confirm_group(world, target, "电商发票归档验证")
    with engine.connect() as connection:
        task_id, order_no = connection.execute(
            text(
                "SELECT l.task_id, o.order_no FROM task_lines l "
                "JOIN source_purchase_orders o ON o.id=l.purchase_order_id "
                "WHERE l.received_amount > 0"
            )
        ).one()
    directory = SourceDirectory(engine)
    root = tmp_path / "share"
    root.mkdir()
    archive = ContractArchive(None, root)
    tasks = TaskService(engine, directory, archive=archive, invoice_files_reader=invoice_file_scope)
    signed = SignedContractService(engine, directory, archive, logistics_scope=SCOPE)
    files = InvoiceFileService(engine, archive, logistics_scope=SCOPE)
    body = InvoiceFileUpload(
        files=[{"filename": f"{TICKET}.pdf", "content": base64.b64encode(PDF).decode(), "invoiceNo": ""}]
    )
    detail = tasks.detail(task_id)
    assert detail.invoiceFiles.upload.allowed and detail.invoiceFiles.pendingCount == 1
    with pytest.raises(ApiError):
        files.upload(body, USER, line="trade")
    other = tmp_path / "trade"
    other.mkdir()
    both = ContractArchive(other, root)
    trade = InvoiceFileService(engine, both, logistics_scope=SCOPE)
    assert trade.upload(body, USER, line="trade").items[0].status == "not_ready"
    scoped = SignedContractService(engine, directory, both, logistics_scope=SCOPE)
    assert scoped.process_content("a.pdf", PDF, order_no, USER, line="trade").status == "unmatched"
    assert not list(other.iterdir())
    wrong = SignedContractService(engine, directory, archive, logistics_scope="other")
    assert wrong.process_content("a.pdf", PDF, order_no, USER).status == "failed"
    assert not list(root.iterdir())
    scope = TaskUploadScope(taskId=str(task_id))
    with pytest.raises(ApiError, match="业务端"):
        trade.upload(body.model_copy(update={"taskScope": scope}), USER, line="trade")
    result = signed.process_content(
        "1836_电商供应商1.pdf", PDF, "", USER, line="ecommerce", queued_scope=scope
    )
    assert result.status == "saved", result
    folder = root / "开票资料" / "2026年10月" / f"1836_上海毅烁供应链管理有限公司_{NUMBER}"
    assert Path(result.archivePath) == folder / f"1836_电商供应商1_{order_no}.pdf"
    assert signed.process_content(f"{order_no}.pdf", PDF, "", USER).status == "saved"
    assert signed.process_content("a.pdf", PDF + b"x", order_no, USER).status == "conflict"
    assert signed.process_content("1836_电商供应商1.pdf", PDF, "", USER, line="ecommerce").status == "saved"
    invoice = files.upload(body.model_copy(update={"taskScope": scope}), USER, line="ecommerce").items[0]
    assert invoice.status == "saved", invoice
    assert invoice.archivePaths == [str(folder / f"发票_{TICKET}.pdf")]
    assert files.upload(body, USER).items[0].archivePaths == invoice.archivePaths
    body.files[0].content = base64.b64encode(PDF + b"x").decode()
    assert files.upload(body, USER, line="ecommerce").items[0].status == "conflict"
    assert Path(invoice.archivePaths[0]).read_bytes() == PDF
    assert len(list(folder.iterdir())) == 2 and all(p.is_file() for p in folder.iterdir())
    assert Path(result.archivePath).read_bytes() == PDF
    detail = tasks.detail(task_id)
    assert detail.signedContracts[0].uploaded
    assert detail.invoiceFiles.archiveStatus == "ready"
    assert detail.invoiceFiles.items[0].archivePath == invoice.archivePaths[0]
    assert detail.invoiceFiles.items[0].recordNumber == NUMBER
    viewer = InvoiceFileViewService(engine, archive, invoice_file_scope)
    file_id = int(detail.invoiceFiles.items[0].fileId)
    assert viewer.read(task_id, file_id) == (f"发票_{TICKET}.pdf", "application/pdf", PDF)


def test_revoke_ecommerce_from_grouped_detail(engine, tmp_path):
    _, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    directory = SourceDirectory(engine)
    archive = ContractArchive(None, tmp_path)
    tasks = TaskService(engine, directory, archive=archive, invoice_files_reader=invoice_file_scope)
    signed = SignedContractService(engine, directory, archive, logistics_scope=SCOPE)
    first = signed.process_content("1836_电商供应商1.pdf", PDF, "", USER, line="ecommerce")
    with engine.connect() as db:
        task_id = db.execute(
            text(
                "SELECT l.task_id FROM task_lines l JOIN task_signed_contracts s "
                "ON s.purchase_order_id=l.purchase_order_id LIMIT 1"
            )
        ).scalar_one()
    group = SupplierTaskService(tasks)
    doc = next(d for d in group.detail(task_id).signedContracts if d.uploaded)
    assert doc.revoke.allowed
    SignedContractRevokeService(engine).revoke(
        int(doc.taskId),
        int(doc.orderId),
        SignedContractRevoke(requestId=uuid4(), contractId=doc.contractId),
        USER,
        line="ecommerce",
    )
    assert not any(d.uploaded for d in group.detail(task_id).signedContracts)
    second = signed.process_content("1836_电商供应商1.pdf", PDF + b"2", "", USER, line="ecommerce")
    assert second.status == "saved" and Path(second.archivePath).read_bytes() == PDF + b"2"
    assert Path(first.archivePath).read_bytes() == PDF


def test_concurrent_revoke_only_one_event(engine, tmp_path):
    if engine.dialect.name != "mysql":
        pytest.skip("并发撤销需要 MySQL 命名锁")
    _, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    signed = SignedContractService(
        engine, SourceDirectory(engine), ContractArchive(None, tmp_path), logistics_scope=SCOPE
    )
    assert signed.process_content("1836_电商供应商1.pdf", PDF, "", USER, line="ecommerce").status == "saved"
    with engine.connect() as db:
        task_id, order_id, contract_id = db.execute(
            text(
                "SELECT l.task_id, s.purchase_order_id, s.id FROM task_lines l JOIN task_signed_contracts s "
                "ON s.purchase_order_id=l.purchase_order_id LIMIT 1"
            )
        ).one()
    gate = Barrier(2)
    service = SignedContractRevokeService(engine)

    def submit():
        body = SignedContractRevoke(requestId=uuid4(), contractId=str(contract_id))
        gate.wait(timeout=10)
        try:
            service.revoke(task_id, order_id, body, USER, line="ecommerce")
        except ApiError as exc:
            return exc.status
        return 200

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        assert sorted(item.result(timeout=20) for item in futures) == [200, 409]
    with engine.connect() as db:
        assert (
            db.scalar(text("SELECT count(*) FROM task_events WHERE event_type='signed_contract_revoked'"))
            == 1
        )


def test_directory_needs_full_export_identity():
    head = {
        "container_no": "1836",
        "company": "上海毅烁供应链管理有限公司",
        "record_no": NUMBER,
        "export_on": date(2026, 11, 20),
    }
    assert ecommerce_folder(head) == Path(
        "开票资料", "2026年11月", f"1836_上海毅烁供应链管理有限公司_{NUMBER}"
    )
    for key in head:
        with pytest.raises(ApiError):
            ecommerce_folder({**head, key: None})
