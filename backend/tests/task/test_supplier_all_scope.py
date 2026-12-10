"""全部档案范围：双线统一分页及统计，行身份不变，写接口仍要求具体业务线。"""

import pytest
from backend.modules.source.public import SourceDirectory
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationSave
from backend.modules.task.dto.supplier_group_dto import GroupSave, SupplierNotifySave, SupplierProfileQuery
from backend.modules.task.dto.supplier_owner_dto import OwnerChange, OwnerSave
from backend.modules.task.service.supplier_profile_service import SupplierProfileService
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_business_lines import manual
from backend.tests.test_supplier_owners import ACTOR, change, persist
from backend.tests.test_supplier_owners import setup as setup
from pydantic import ValidationError


def test_all_scope_has_global_pagination_real_line_and_combined_counts(setup, engine):
    owners, rows = setup
    trade = rows[0]
    ec = manual(engine, trade.supplierName)
    persist(owners, change([trade]))
    body = OwnerChange(
        businessLine="ecommerce",
        items=[{"supplierId": ec.supplierId, "revision": 0}],
        memberId=2,
        effectiveDate=owners.options().today,
    )
    preview = owners.preview(body, ACTOR)
    owners.save(OwnerSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    service = SupplierProfileService(engine, SourceDirectory(engine))
    # 供应商级：外贸夹具是两家不同供应商，加电商手工建档共三家，一页一行。
    pages = [
        service.browse(SupplierProfileQuery(businessLine="all", pageSize=1, page=page), ACTOR)
        for page in (1, 2, 3)
    ]
    first, second, third = pages
    assert all(page.total == 3 and page.pages == 3 for page in pages)
    assert len({page.items[0].supplierId for page in pages}) == 3
    assert {row.businessLine for page in pages for row in page.items} == {"trade", "ecommerce"}
    assert first.counts == second.counts == third.counts
    assert first.counts["all"] == 3 and first.counts["assigned"] == 2
    assert first.counts["unassigned"] == 1
    assert first.manage.allowed and not first.bulkOwners.allowed
    assert "先选择外贸或电商" in first.bulkOwners.reason
    ec_row = next(row for page in pages for row in page.items if row.businessLine == "ecommerce")
    assert ec_row.owners[0].current.memberName == "范宇洁"
    filtered = service.browse(SupplierProfileQuery(businessLine="all", status="assigned"), ACTOR)
    assert filtered.total == 2 and str(ec.supplierId) in {item.supplierId for item in filtered.items}
    assert filtered.counts == first.counts
    missing = service.browse(SupplierProfileQuery(businessLine="all", supplierName="不存在"), ACTOR)
    assert missing.total == 0 and missing.counts == first.counts
    assert service.browse(SupplierProfileQuery(businessLine="trade"), ACTOR).total == 2
    ecommerce_page = service.browse(SupplierProfileQuery(businessLine="ecommerce"), ACTOR)
    assert ecommerce_page.total == 1 and ecommerce_page.bulkOwners.allowed
    readonly = service.browse(SupplierProfileQuery(businessLine="all"), "service:test")
    assert not readonly.manage.allowed and not readonly.bulkOwners.allowed


@pytest.mark.parametrize("model", [GroupSave, SupplierNotifySave, OwnerChange, ConfigurationSave])
def test_all_is_never_accepted_as_a_write_identity(model):
    with pytest.raises(ValidationError) as error:
        model.model_validate({"businessLine": "all"})
    assert any(
        item["loc"] == ("businessLine",) and item["type"] == "literal_error" for item in error.value.errors()
    )
