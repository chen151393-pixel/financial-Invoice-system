"""统一配置的隔离、原子提交、版本冲突、权限和六类供应商口径。"""

from datetime import timedelta

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.source.dto.supplier_dto import SupplierSave
from backend.modules.source.public import SourceDirectory
from backend.modules.source.service.supplier_service import SupplierService
from backend.modules.task.dao import supplier_group_dao, supplier_owner_dao, supplier_setting_dao
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationChange, ConfigurationSave
from backend.modules.task.dto.supplier_group_dto import SupplierProfileQuery
from backend.modules.task.dto.supplier_owner_dto import OwnerQuery
from backend.modules.task.dto.task_dto import TaskBoardQuery
from backend.modules.task.service import supplier_configuration_service as configuration
from backend.modules.task.service.supplier_configuration_service import SupplierConfigurationService
from backend.modules.task.service.supplier_group_service import SupplierGroupService
from backend.modules.task.service.supplier_owner_reader import china_today
from backend.modules.task.service.supplier_profile_service import SupplierProfileService
from backend.tests.review.test_ecommerce_supplier_orders import approve_two
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_owners import ACTOR, change, persist
from backend.tests.test_supplier_owners import setup as setup
from backend.tests.test_supplier_profiles import Wecom
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def unified(setup, engine):
    _, rows = setup
    directory = SourceDirectory(engine)
    wecom = Wecom()
    groups = SupplierGroupService(engine, directory, wecom)
    return SupplierConfigurationService(engine, groups), rows, wecom


def test_supplier_rows_are_scoped_and_stable_before_filters_and_pagination(unified, engine, ns):
    _, rows, _ = unified
    other = purchase("202")
    other[1]["custrecord_swc_subpo_vendor"] = {"id": "99", "refName": "第三个供应商"}
    save(ns, engine, bundle([other], [customs("870")]))
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    first = profiles.browse(SupplierProfileQuery(pageSize=1), ACTOR)
    assert len(first.items) == 1 and first.total == 3
    second = profiles.browse(SupplierProfileQuery(page=2, pageSize=1), ACTOR)
    third = profiles.browse(SupplierProfileQuery(page=3, pageSize=1), ACTOR)
    # 三页合计覆盖全部供应商且不重复；分页不影响总数口径。
    assert len({str(item.supplierId) for item in first.items + second.items + third.items}) == 3
    assert len(second.items) == len(third.items) == 1
    filtered = profiles.browse(SupplierProfileQuery(supplierName="不存在的供应商"), ACTOR)
    assert not filtered.items
    ecommerce = profiles.browse(SupplierProfileQuery(businessLine="ecommerce"), ACTOR)
    assert not ecommerce.items


def body_for(rows, **patch):
    row = rows[0]
    return ConfigurationChange(
        supplierId=row.supplierId,
        notifyEnabled=False,
        notifyRevision=0,
        chatId="exact1",
        groupEnabled=True,
        groupRevision=0,
        ownerChanges=[
            {
                "memberId": 1,
                "revision": row.revision,
                "effectiveDate": china_today(),
                "reason": "统一采购分工",
            }
        ],
        **patch,
    )


def commit(service, body):
    preview = service.preview(body, ACTOR)
    return service.save(ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)


def test_ecommerce_title_owners_are_saved_separately_and_frozen_on_tasks(unified, engine):
    service, _, _ = unified
    suppliers = SupplierService(engine)
    supplier_name = "任丘市科迈五金制品厂"
    supplier = suppliers.save(SupplierSave(name=supplier_name), ACTOR)
    regular = suppliers.save(SupplierSave(name="电商供应商2"), ACTOR)
    first_title = "上海毅烁供应链管理有限公司"
    second_title = "上海绎视数码科技有限公司"

    def configure():
        detail = service.detail(supplier.supplierId, "ecommerce", ACTOR)
        assert len(detail.owners) == 5
        assert {row.purchaseTitle for row in detail.owners} >= {None, first_title, second_title}
        changes = [
            {"purchaseTitle": title, "memberId": member, "revision": 0, "effectiveDate": china_today()}
            for title, member in ((first_title, 1), (second_title, 2), (None, 3))
        ]
        body = ConfigurationChange(
            businessLine="ecommerce",
            supplierId=supplier.supplierId,
            notifyEnabled=True,
            notifyRevision=0,
            groupRevision=0,
            ownerChanges=changes,
        )
        rejected = body.model_copy(
            update={
                "ownerChanges": [
                    body.ownerChanges[0].model_copy(update={"purchaseTitle": "HONGKONG C-B CONNECT LIMITED"})
                ]
            }
        )
        with pytest.raises(ApiError, match="请选择允许开票"):
            service.preview(rejected, ACTOR)
        assert commit(service, body).savedOwners == 3
        with engine.connect() as connection:
            assert {
                row["purchase_title"]: row["member_name"]
                for row in supplier_owner_dao.records(connection, supplier.supplierId)
            } == {first_title: "王萍", second_title: "范宇洁", None: "徐彩凤"}
        regular_body = body.model_copy(update={"supplierId": regular.supplierId})
        assert (
            commit(
                service, regular_body.model_copy(update={"ownerChanges": [body.ownerChanges[-1]]})
            ).savedOwners
            == 1
        )

    board, groups = approve_two(engine, other_title=True, configure=configure, first_supplier=supplier_name)
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    by_title = profiles.browse(
        SupplierProfileQuery(businessLine="ecommerce", purchaseOwner="王萍，范宇"), ACTOR
    )
    assert by_title.total == 1 and by_title.items[0].supplierName == supplier_name
    assert len(by_title.items[0].owners) == 3
    by_default = profiles.browse(
        SupplierProfileQuery(businessLine="ecommerce", purchaseOwner="徐彩凤", pageSize=1, page=2), ACTOR
    )
    assert by_default.total == 2 and len(by_default.items) == 1
    page = board.browse(TaskBoardQuery(businessLine="ecommerce", supplierName=supplier_name))
    assert {row.task.company: row.task.purchaseOwner for row in page.items} == {
        first_title: "王萍",
        second_title: "范宇洁",
    }
    assert all(
        groups.detail(int(row.task.id)).task.purchaseOwner == row.task.purchaseOwner for row in page.items
    )
    page = board.browse(TaskBoardQuery(businessLine="ecommerce", supplierName="电商供应商2"))
    assert {row.task.company: row.task.purchaseOwner for row in page.items} == {
        first_title: "徐彩凤",
        second_title: "徐彩凤",
    }


def test_ecommerce_title_changes_preserve_history_and_cancel_displaced_plans(unified, engine):
    service, _, _ = unified
    supplier = SupplierService(engine).save(SupplierSave(name="任意电商供应商"), ACTOR)
    source = "上海绎视数码科技有限公司"
    target = "上海绎色数码科技有限公司"
    today = china_today()
    tomorrow = today + timedelta(days=1)

    def change(*entries):
        detail = service.detail(supplier.supplierId, "ecommerce", ACTOR)
        scopes = {owner.purchaseTitle: owner for owner in detail.owners}
        return ConfigurationChange(
            supplierId=supplier.supplierId,
            businessLine="ecommerce",
            notifyEnabled=detail.profile.notify.enabled,
            notifyRevision=detail.profile.notify.revision,
            groupRevision=0,
            ownerChanges=[
                {
                    "purchaseTitle": title,
                    "revision": scopes[title].revision,
                    "memberId": member,
                    "effectiveDate": day,
                }
                for title, member, day in entries
            ],
        )

    commit(service, change((source, 1, today)))
    commit(service, change((source, 2, tomorrow + timedelta(days=1))))
    move = change((source, None, tomorrow), (target, 1, tomorrow))
    preview = service.preview(move, ACTOR)
    assert [(row.purchaseTitle, row.enabled) for row in preview.ownerChanges] == [
        (source, False),
        (target, True),
    ]
    saved = ConfigurationSave(**move.model_dump(), previewToken=preview.previewToken)
    assert service.save(saved, ACTOR).savedOwners == 2
    with pytest.raises(ApiError, match="人员关联已被修改"):
        service.save(saved, ACTOR)
    with engine.connect() as connection:
        assert supplier_owner_dao.effective(connection, supplier.supplierId, today, source)["member_id"] == 1
        assert supplier_owner_dao.effective(connection, supplier.supplierId, tomorrow, source) is None
        assert (
            supplier_owner_dao.effective(
                connection, supplier.supplierId, tomorrow + timedelta(days=1), source
            )
            is None
        )
        assert (
            supplier_owner_dao.effective(connection, supplier.supplierId, tomorrow, target)["member_id"] == 1
        )
        assert len(supplier_owner_dao.title_records(connection, supplier.supplierId, source)) == 3
    commit(service, change((source, 2, tomorrow + timedelta(days=2))))
    with engine.connect() as connection:
        assert supplier_owner_dao.effective(connection, supplier.supplierId, tomorrow, source) is None
        assert (
            supplier_owner_dao.effective(
                connection, supplier.supplierId, tomorrow + timedelta(days=2), source
            )["member_id"]
            == 2
        )


def test_three_settings_saved_together_and_same_name_other_line_isolated(unified, engine):
    service, rows, _ = unified
    ecommerce = SupplierService(engine).save(SupplierSave(name=rows[0].supplierName), ACTOR)
    assert commit(service, body_for(rows)).savedOwners == 1
    detail = service.detail(rows[0].supplierId, "trade", ACTOR)
    assert not detail.profile.notify.enabled and detail.profile.binding.chatId == "exact1"
    assert [row.current.memberName for row in detail.owners] == ["王萍"]
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    query = SupplierProfileQuery(businessLine="all", owner="owner1", purchaseOwner="王", status="notify_off")
    filtered = profiles.browse(query, ACTOR)
    assert filtered.total == 1 and filtered.items[0].supplierId == str(rows[0].supplierId)
    assert filtered.counts["all"] == 3
    for patch in ({"owner": "王萍"}, {"purchaseOwner": "采购王女士"}, {"status": "unassigned"}):
        assert profiles.browse(query.model_copy(update=patch), ACTOR).total == 0
    separate = service.detail(ecommerce.supplierId, "ecommerce", ACTOR)
    assert separate.profile.notify.enabled and separate.profile.binding is None
    assert separate.owners[0].current is None
    with pytest.raises(ApiError, match="不属于当前业务线"):
        service.preview(body_for(rows).model_copy(update={"businessLine": "ecommerce"}), ACTOR)


def test_owner_write_failure_rolls_back_group_and_notification(unified, engine, monkeypatch):
    service, rows, _ = unified
    body = body_for(rows)
    preview = service.preview(body, ACTOR)

    def fail(*args, **kwargs):
        raise IntegrityError("owner-save", {}, Exception("forced-conflict"))

    monkeypatch.setattr(configuration, "apply_owner_change", fail)
    with pytest.raises(ApiError, match="配置已被其他操作修改"):
        service.save(ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    with engine.connect() as connection:
        assert supplier_setting_dao.get(connection, body.supplierId) is None
        assert supplier_group_dao.by_supplier(connection, body.supplierId) is None
        assert supplier_owner_dao.records(connection) == []


def test_owner_reason_can_be_empty_or_omitted_and_saved(unified, engine):
    service, rows, _ = unified
    payload = body_for(rows).model_dump(mode="json")
    payload["ownerChanges"][0].pop("reason")
    body = ConfigurationChange.model_validate(payload)
    assert commit(service, body).savedOwners == 1
    with engine.connect() as connection:
        assert all(record["reason"] == "" for record in supplier_owner_dao.records(connection))


@pytest.mark.parametrize("enabled", [False, True])
def test_notification_is_the_only_group_enable_switch(unified, enabled):
    service, rows, _ = unified
    body = body_for(rows).model_copy(
        update={"notifyEnabled": enabled, "groupEnabled": not enabled, "ownerChanges": []}
    )
    assert service.preview(body, ACTOR).groupEnabled is enabled
    commit(service, body)
    detail = service.detail(rows[0].supplierId, "trade", ACTOR)
    assert detail.profile.notify.enabled is enabled
    assert detail.profile.binding.enabled is enabled


def test_turning_notification_off_keeps_binding_without_live_group_access(unified):
    service, rows, wecom = unified
    body = body_for(rows).model_copy(update={"notifyEnabled": True, "ownerChanges": []})
    commit(service, body)
    off = body.model_copy(update={"notifyEnabled": False, "notifyRevision": 1, "groupRevision": 1})
    wecom.fail = True
    commit(service, off)
    detail = service.detail(rows[0].supplierId, "trade", ACTOR)
    assert not detail.profile.notify.enabled and not detail.profile.binding.enabled
    assert detail.profile.binding.chatId == "exact1"


def test_stale_preview_and_changed_live_group_cannot_overwrite(unified):
    service, rows, wecom = unified
    body = body_for(rows)
    preview = service.preview(body, ACTOR)
    wecom.items[3]["groupName"] = "企微已修改的群名称"
    with pytest.raises(ApiError, match="企微群信息已变化"):
        service.save(ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    fresh = service.preview(body, ACTOR)
    saved = ConfigurationSave(**body.model_dump(), previewToken=fresh.previewToken)
    service.save(saved, ACTOR)
    with pytest.raises(ApiError, match="已变化"):
        service.save(saved, ACTOR)


def test_preview_binds_actor_invalid_member_and_readonly(unified):
    service, rows, _ = unified
    body = body_for(rows)
    preview = service.preview(body, ACTOR)
    with pytest.raises(ApiError, match="预览后配置"):
        service.save(
            ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), "user:another"
        )
    invalid = body.model_dump()
    invalid["ownerChanges"][0]["memberId"] = 9999
    with pytest.raises(ApiError, match="负责人不存在"):
        service.preview(ConfigurationChange(**invalid), ACTOR)
    with pytest.raises(ApiError, match="服务身份只读"):
        service.preview(body, "service:readonly")


def test_assigned_cards_count_suppliers_before_pagination_and_future_is_unassigned(setup, engine):
    owners, rows = setup
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    # 供应商级计数：未来安排不算已生效；有当前生效人员即已分配。
    persist(owners, change([rows[0]]))
    assert profiles.browse(SupplierProfileQuery(status="unassigned"), ACTOR).total == 1
    future = china_today() + timedelta(days=3)
    persist(owners, change([rows[1]], member=2, day=future))
    assert profiles.browse(SupplierProfileQuery(purchaseOwner="范宇洁"), ACTOR).total == 0
    assert profiles.browse(SupplierProfileQuery(status="assigned"), ACTOR).total == 1
    current = owners.browse(OwnerQuery()).items[1]
    persist(owners, change([current], member=2))
    result = profiles.browse(SupplierProfileQuery(status="assigned", pageSize=1), ACTOR)
    assert result.total == result.counts["assigned"] == 2
    assert result.counts["unassigned"] == 0 and len(result.items[0].owners) == 1
    assert profiles.browse(SupplierProfileQuery(status="assigned", supplierName="不存在"), ACTOR).total == 0
    empty = SupplierService(engine).save(SupplierSave(name="没有抬头的电商供应商"), ACTOR)
    ecommerce = profiles.browse(SupplierProfileQuery(businessLine="ecommerce", status="unassigned"), ACTOR)
    assert ecommerce.total == ecommerce.counts["unassigned"] == 1 and ecommerce.items[0].supplierId == str(
        empty.supplierId
    )


def test_http_configuration_page_permission_and_authenticated_operator(context, engine, unified):
    _, rows, _ = unified
    with TestClient(create_app(context.settings, context.ns, engine)) as client:
        root = "/api/task/supplier-configurations"
        assert client.get(f"{root}/{rows[0].supplierId}").status_code == 401
        headers = {"Origin": context.settings.origin}
        assert (
            client.post(
                "/api/session",
                headers=headers,
                json={"username": "admin", "password": context.settings.admin_password},
            ).status_code
            == 200
        )
        detail = client.get(f"{root}/{rows[0].supplierId}")
        assert detail.status_code == 200 and len(detail.json()["owners"]) == 1
        body = (
            body_for(rows).model_copy(update={"chatId": None, "groupEnabled": False}).model_dump(mode="json")
        )
        preview = client.post(root + "/preview", headers=headers, json=body)
        assert preview.status_code == 200
        saved = client.post(
            root + "/save", headers=headers, json={**body, "previewToken": preview.json()["previewToken"]}
        )
        assert saved.status_code == 200 and saved.json()["savedOwners"] == 1
        profiles = "/api/task/supplier-groups/profiles/query"
        matched = client.post(profiles, headers=headers, json={"purchaseOwner": "王萍"})
        assert matched.status_code == 200 and matched.json()["total"] == 1
        assert matched.json()["items"][0]["supplierId"] == str(rows[0].supplierId)
        invalid = client.post(profiles, headers=headers, json={"purchaseOwner": "王" * 121})
        assert invalid.status_code == 400
        assert (
            client.post(
                root + "/preview",
                headers={**headers, "Authorization": "Bearer " + context.settings.service_key},
                json=body,
            ).status_code
            == 403
        )
