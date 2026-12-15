"""供应商群配置接口。"""

from fastapi import APIRouter

from backend.core.dependencies import BusinessLine, Owner, check_line

from ..dto.supplier_group_dto import (
    GroupQuery,
    GroupSave,
    SupplierGroupMatch,
    SupplierNotifySave,
    SupplierProfileQuery,
    WecomGroupQuery,
)
from ..vo.supplier_group_vo import (
    GroupBinding,
    GroupList,
    SupplierList,
    SupplierNotify,
    SupplierProfileList,
    WecomGroupList,
)


def create_router(service, profiles):
    router = APIRouter(prefix="/api/tasks/supplier-groups", tags=["供应商群配置"])

    @router.post("/profiles/query", response_model=SupplierProfileList)
    def profile_list(body: SupplierProfileQuery, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return profiles.browse(body, owner)

    @router.post("/profiles/notify", response_model=SupplierNotify)
    def profile_notify(body: SupplierNotifySave, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return profiles.set_notify(body, owner)

    @router.post("/query", response_model=GroupList)
    def browse(body: GroupQuery, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.browse(body, owner)

    @router.post("/suppliers/query", response_model=SupplierList)
    def suppliers(body: GroupQuery, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.supplier_options(body)

    @router.post("/wecom/query", response_model=WecomGroupList)
    def wecom_groups(body: WecomGroupQuery, owner: Owner):
        return service.search_wecom(body, owner)

    @router.post("/wecom/match", response_model=WecomGroupList)
    def match_groups(body: SupplierGroupMatch, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.match_wecom(body, owner)

    @router.post("/save", response_model=GroupBinding)
    def save(body: GroupSave, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.save(body, owner)

    combined = APIRouter()
    combined.add_api_route(
        "/api/task/supplier-groups/profiles/query",
        profile_list,
        methods=["POST"],
        response_model=SupplierProfileList,
        tags=["供应商群配置"],
    )
    for path, endpoint, response in (
        ("/profiles/notify", profile_notify, SupplierNotify),
        ("/query", browse, GroupList),
        ("/suppliers/query", suppliers, SupplierList),
        ("/wecom/query", wecom_groups, WecomGroupList),
        ("/wecom/match", match_groups, WecomGroupList),
        ("/save", save, GroupBinding),
    ):
        combined.add_api_route(
            "/api/task/supplier-groups" + path,
            endpoint,
            methods=["POST"],
            response_model=response,
            tags=["供应商群配置"],
        )
    # 旧 tasks 路径保留一个版本，已知调用方升级后移除。
    combined.include_router(router)
    return combined
