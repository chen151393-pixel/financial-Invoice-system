"""隔离验证两盘、跨柜、迁移保护和旧任务晚到。"""

from unittest.mock import Mock

import pytest
from alembic import command
from backend.integrations.contract_archive import ContractArchive
from backend.manage import SCHEMA_INI, _config
from backend.modules.matching.public import InvoiceMatchingChanged
from backend.modules.matching.service.invoice_archive_worker import InvoiceArchiveWorker
from backend.modules.matching.service.invoice_file_service import InvoiceFileService
from backend.modules.sync.dto.lemon_invoice_dto import PullLemonInvoices
from backend.tests.matching.test_invoice_archive import job, pdf
from backend.tests.review.test_ecommerce_task_recovery import NUMBER, approve_finance, setup_case
from backend.tests.review.test_logistics_customs_match import SCOPE
from backend.tests.sync.lemon_detail_fixtures import full_invoice
from backend.tests.sync.test_lemon_detail_matching import flow_settings, target
from backend.tests.sync.test_lemon_invoices import OWNER, body, make_services
from backend.tests.test_matching import confirm_group
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import world as world
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from backend.tests.test_task import approve


def ticket(engine, env, buyer, seller, name, unit, quantity, amount, note=""):
    _, service, upstream, events = make_services(engine, flow_settings(env))
    upstream.allowed[0]["name"] = buyer
    raw = full_invoice(Name=seller, Amount=amount, Tax="0", AdValoremTaxTotals=amount, Note=note)
    raw["Detail"]["invoiceEntries"][0].update(name=name, unit=unit, quality=quantity, taxRate="0", model="")
    upstream.rows = [raw]
    service.pull(OWNER, PullLemonInvoices(**body()))
    return events, raw["Number"]


def test_ecommerce_order_only_writes_to_ecommerce(engine, env, world, tmp_path):
    _, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, OWNER).approved
    approve_finance(approvals, 1, OWNER)
    company = "上海毅烁供应链管理有限公司"
    _, number = ticket(engine, env, company, "电商供应商1", "哑铃", "套", "150", "1500")
    confirm_group(world, target(engine), "电商自动归档")
    trade, ecommerce = tmp_path / "trade", tmp_path / "ecommerce"
    trade.mkdir()
    ecommerce.mkdir()
    source = Mock()
    source.download.return_value = ("ticket.pdf", pdf(number))
    files = InvoiceFileService(engine, ContractArchive(trade, ecommerce), logistics_scope=SCOPE)
    InvoiceArchiveWorker(files, source).run_once()
    assert job(engine)["status"] == "saved", job(engine)
    path = ecommerce / "开票资料" / "2026年10月" / f"1836_{company}_{NUMBER}" / f"发票_{number}.pdf"
    assert path.read_bytes() == source.download.return_value[1] and not list(trade.iterdir())


def test_multiple_declarations_and_late_result(engine, env, ns, world, tmp_path):
    orders = [purchase("200", "870"), purchase("201", "871")]
    declarations = [customs("870"), customs("871")]
    for order in orders:
        order[2][1][1]["custrecord_swc_subpo_item_bgname"] = "墨水"
    for declaration in declarations:
        declaration[2][1][1]["custrecord_swc_delare_name"] = "墨水"
    save(ns, engine, bundle(orders, declarations))
    for record in ("CD870", "CD871"):
        approve(world, record, "合并品名")
    events, number = ticket(
        engine, env, "采购公司A", "上海 供应商（有限）公司", "墨水", "个", "40", "241.00", "SUB-200 SUB-201"
    )
    key = target(engine)
    confirm_group(world, key, "一票多柜")
    source = Mock()
    worker = InvoiceArchiveWorker(InvoiceFileService(engine, ContractArchive(tmp_path)), source)
    content = pdf(number)

    def refresh(invoice):
        with engine.begin() as conn:
            events.publish(conn, InvoiceMatchingChanged((key,), OWNER, "重新确认"))
        return "ticket.pdf", content

    source.download.side_effect = refresh
    worker.run_once()
    assert not list(tmp_path.rglob("*.pdf")) and job(engine)["attempts"] == 0
    source.download.side_effect = None
    source.download.return_value = ("ticket.pdf", content)
    worker.run_once()
    assert job(engine)["status"] == "saved"
    assert {p.parent.name for p in tmp_path.rglob(f"发票_{number}.pdf")} == {"CD870_REAL870", "CD871_REAL871"}
    assert len(rows(engine, "SELECT id FROM matching_invoice_files")) == 2
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    with pytest.raises(RuntimeError, match="保留发票自动归档任务"):
        command.downgrade(config, "0097_task_upload_scope")
    assert job(engine)["status"] == "saved"
