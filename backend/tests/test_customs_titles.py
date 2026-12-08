"""批次抬头归属：授权选项、持久恢复、重复导入、冲突原子性、分页及计数。"""

import pytest
from alembic import command
from backend.core.errors import ApiError
from backend.manage import SCHEMA_INI, _config
from backend.modules.review.dto.customs_receipt_dto import CustomsImportRequest, CustomsReceiptQuery
from backend.modules.review.service.customs_import_service import CustomsImportService
from backend.modules.review.service.customs_receipt_service import CustomsReceiptService
from backend.tests.test_customs_receipts import row, xlsx
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import inspect, text

TITLES = [{"id": "100", "name": "上海毅鑫"}, {"id": "200", "name": "广州测试"}]


@pytest.fixture
def imports(schema_engine, tmp_path):
    receipts = CustomsReceiptService(schema_engine, title_reader=lambda: TITLES)
    return CustomsImportService(schema_engine, receipts, tmp_path / "uploads")


def submit(imports, title="100", numbers=("REAL001",)):
    return imports.enqueue(
        CustomsImportRequest(
            titleId=title,
            filename="海关.xlsx",
            content=xlsx([row(number, "01", "相纸", "张", 10) for number in numbers]),
        ),
        "admin",
    )


def test_titles_search_and_required_authorized_selection(imports):
    assert imports.receipts.titles("毅鑫").items[0].id == "100"
    assert imports.receipts.titles("200").items[0].name == "广州测试"
    assert imports.receipts.titles("不存在").items == []
    for title in ("", "999"):
        with pytest.raises(ApiError, match="请选择|授权账套"):
            submit(imports, title)
    assert imports.browse("admin").items == []
    assert not imports.upload_root.exists()


def test_queue_freezes_title_and_restart_does_not_need_upstream(imports):
    job = submit(imports, numbers=("REAL001", "REAL002"))
    assert (job.titleId, job.titleName) == ("100", "上海毅鑫")
    receipts = CustomsReceiptService(imports.engine)
    recovered = CustomsImportService(imports.engine, receipts, imports.upload_root)
    recovered.process_next()
    result = recovered.browse("admin").items[0]
    assert result.status == "completed" and result.result.titleName == "上海毅鑫"
    page = receipts.browse(CustomsReceiptQuery(titleId="100", pageSize=1))
    assert (page.total, page.counts.receipts, page.counts.items, page.counts.nsMissing) == (2, 2, 2, 2)
    assert page.items[0].titleName == "上海毅鑫" and page.pages == 2
    assert receipts.browse(CustomsReceiptQuery(titleId="200")).counts.receipts == 0
    assert receipts.browse(CustomsReceiptQuery(titleId="100", page=2, pageSize=1)).items[0].titleId == "100"


def test_repeat_import_preserves_revision_and_other_title_conflict_rolls_back_whole_file(imports):
    submit(imports)
    imports.process_next()
    submit(imports)
    imports.process_next()
    assert imports.browse("admin").items[0].result.unchanged == 1
    submit(imports, "200", ("REAL002", "REAL001"))
    imports.process_next()
    assert imports.browse("admin").items[0].status == "failed"
    assert "上海毅鑫" in imports.browse("admin").items[0].error
    page = imports.receipts.browse(CustomsReceiptQuery())
    assert page.total == 1 and page.items[0].revision == 1
    assert page.items[0].titleName == "上海毅鑫"


def test_legacy_receipt_can_gain_title_without_losing_old_lines(imports):
    imports.receipts.import_file(
        CustomsImportRequest(
            filename="旧.xlsx",
            content=xlsx(
                [
                    row("REAL001", "01", "相纸", "张", 10),
                ]
            ),
        ),
        "admin",
    )
    assert imports.receipts.browse(CustomsReceiptQuery()).items[0].titleName == ""
    submit(imports)
    imports.process_next()
    item = imports.receipts.browse(CustomsReceiptQuery()).items[0]
    assert (item.titleId, item.revision) == ("100", 2)
    with imports.engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM review_customs_receipt_lines")).scalar() == 2


def test_migration_preserves_legacy_data_and_refuses_losing_title(imports):
    config = _config(SCHEMA_INI, imports.engine.url.render_as_string(hide_password=False))
    command.downgrade(config, "0058_settlement_consignees")
    with imports.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO review_customs_import_jobs (file_name,upload_key,actor,status) "
                "VALUES ('旧.xlsx',:key,'admin','pending')"
            ),
            {"key": "a" * 32},
        )
    command.upgrade(config, "head")
    with imports.engine.connect() as connection:
        assert "title_id" in {
            col["name"] for col in inspect(connection).get_columns("review_customs_receipts")
        }
        assert connection.execute(text("SELECT title_id FROM review_customs_import_jobs")).scalar() is None
    submit(imports)
    with pytest.raises(RuntimeError, match="不能自动删除抬头归属"):
        command.downgrade(config, "0058_settlement_consignees")
