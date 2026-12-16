"""业务归属过滤：开票跟进按外贸／电商分别统计，应收与回写均隔离电商和外贸。"""

from datetime import UTC, datetime

import pytest
from backend.core.errors import ApiError
from backend.modules.task.dao import task_dao
from backend.modules.task.dto.recovery_dto import RecoveryQuery
from backend.modules.task.dto.task_dto import TaskBoardQuery
from backend.modules.task.entity import tasks
from backend.modules.task.service.recovery_service import RecoveryService
from backend.modules.task.service.task_board_service import TaskBoardService
from backend.modules.writeback.dto.task_dto import TaskQuery
from backend.modules.writeback.entity import tasks as writeback_tasks
from backend.tests.test_matching import world as world
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import approved as approved
from backend.tests.test_task import engine as engine
from backend.tests.test_task import ns as ns
from backend.tests.test_writeback_prepare import prepared as prepared
from pydantic import ValidationError
from sqlalchemy import select


@pytest.mark.parametrize("model", [RecoveryQuery, TaskBoardQuery, TaskQuery])
def test_legacy_default_and_strict_query_values(model):
    assert model().businessLine == "trade"
    for value in ("all", "trade", "ecommerce"):
        assert model(businessLine=value).businessLine == value
    with pytest.raises(ValidationError):
        model(businessLine="other")


@pytest.mark.parametrize("group_by", ["supplier", "declaration"])
def test_board_filters_before_grouping_counts_and_paging(engine, app_services, approved, group_by):
    assert approved["business_line"] == "trade"
    # 同一供应商、抬头的电商任务：按业务线切换分别统计，全部口径两者都计入。
    with engine.begin() as connection:
        values = dict(connection.execute(select(tasks).where(tasks.c.id == approved["id"])).mappings().one())
        values.pop("id")
        values.update(business_line="ecommerce", group_key="f" * 64)
        connection.execute(tasks.insert().values(**values))
    service = TaskBoardService(engine, app_services["tasks"].directory, app_services["tasks"])
    trade = service.browse(TaskBoardQuery(businessLine="trade", groupBy=group_by, pageSize=1))
    assert trade.availability.allowed and trade.businessLine == "trade"
    assert trade.total == trade.openTotal == 1
    assert sum(node.count for node in trade.nodes) == 1
    assert trade.items[0].task.businessLine == "trade"
    assert trade.items[0].task.id == str(approved["id"])
    assert trade.items[0].taskIds in ([], [str(approved["id"])])
    ecommerce = service.browse(TaskBoardQuery(businessLine="ecommerce", groupBy=group_by, pageSize=1))
    assert ecommerce.availability.allowed and ecommerce.businessLine == "ecommerce"
    assert ecommerce.total == ecommerce.openTotal == 1
    assert ecommerce.items[0].task.businessLine == "ecommerce"
    everything = service.browse(TaskBoardQuery(businessLine="all", groupBy=group_by, pageSize=1))
    assert everything.availability.allowed and everything.businessLine == "all"
    assert everything.total == everything.openTotal == 2
    assert sum(node.count for node in everything.nodes) == 2
    with engine.connect() as connection:
        assert task_dao.get(connection, approved["id"])["status"] == approved["status"]


def test_recovery_scope_controls_cards_options_and_export(engine, approved):
    with engine.begin() as connection:
        values = dict(connection.execute(select(tasks).where(tasks.c.id == approved["id"])).mappings().one())
        values.pop("id")
        values.update(business_line="ecommerce", group_key="e" * 64, review_id=987654, company_id=None)
        connection.execute(tasks.insert().values(**values))
    service = RecoveryService(engine)
    now = datetime.now(UTC)
    results = []
    for line in ("trade", "all"):
        query = RecoveryQuery(businessLine=line, month="all", view="due", pageSize=1)
        result = service.browse(query, now)
        results.append(result)
        assert result.cards.due.tasks == result.list.summary.tasks == 1
        assert result.list.items[0].items[0].taskId == str(approved["id"])
        assert service.export(query, now).count == 1
    assert results[0].cards == results[1].cards
    assert results[0].options == results[1].options
    empty = service.browse(RecoveryQuery(businessLine="ecommerce"), now)
    assert empty.availability.allowed and empty.unclassified.tasks == 1
    assert not empty.list.items and not empty.options.companies
    assert empty.cards.due.tasks == 0
    assert service.export(RecoveryQuery(businessLine="ecommerce"), now).count == 0


def test_ecommerce_customs_month_and_export(engine):
    from backend.tests.review.test_ecommerce_task_recovery import NUMBER, approve_finance, setup_case
    from backend.tests.review.test_logistics_customs_match import SCOPE

    _, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, "customs").approved
    service = RecoveryService(engine, logistics_scope=SCOPE)
    query = RecoveryQuery(businessLine="ecommerce", month="all", view="due")
    assert service.browse(query).cards.due.tasks == 0
    approve_finance(approvals)
    board = service.browse(query)
    assert board.cards.due.tasks == 2 and board.list.total == 2
    assert {t.recordNo for group in board.list.items for t in group.items} == {NUMBER}
    assert all(g.approvedOn and g.businessLine == "ecommerce" for g in board.list.items)
    exported = service.export(query.model_copy(update={"orderNo": NUMBER}))
    assert exported.count == 2 and NUMBER in exported.content
    container = board.list.items[0].items[0].containerNo
    assert container and "柜号" in exported.content and container in exported.content
    assert service.export(query.model_copy(update={"orderNo": container})).count == 2
    assert not service.browse(query.model_copy(update={"businessLine": "trade"})).list.items
    assert RecoveryService(engine, logistics_scope="other").browse(query).unclassified.tasks == 2


def test_writeback_counts_and_paging_share_scope_without_changing_snapshot(engine, prepared):
    with engine.begin() as connection:
        original = dict(
            connection.execute(select(writeback_tasks).where(writeback_tasks.c.id == prepared.task_id))
            .mappings()
            .one()
        )
        values = {key: value for key, value in original.items() if key != "id"}
        values.update(business_line="ecommerce", task_no="FUTURE-ECOMMERCE", fingerprint="e" * 64)
        connection.execute(writeback_tasks.insert().values(**values))
    assert original["business_line"] == "trade"
    for line, total in (("all", 2), ("trade", 1), ("ecommerce", 1)):
        result = prepared.service.list(TaskQuery(businessLine=line, pageSize=1))
        assert result["total"] == result["counts"]["all"] == total
        assert result["availability"]["allowed"]
        if line != "all":
            assert result["items"][0]["businessLine"] == line
        assert sum(item["count"] for item in result["states"]) == total
        page = prepared.service.list(TaskQuery(businessLine=line, page=total + 1, pageSize=1))
        assert not page["items"] and page["counts"] == result["counts"]
    with pytest.raises(ApiError, match="当前业务端"):
        prepared.service.check_task_line(prepared.task_id, "ecommerce")
    with engine.connect() as connection:
        current = dict(
            connection.execute(select(writeback_tasks).where(writeback_tasks.c.id == prepared.task_id))
            .mappings()
            .one()
        )
    assert current == original
