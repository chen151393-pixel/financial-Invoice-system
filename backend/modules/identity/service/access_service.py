"""权限管理：同步范围、部门默认角色、个人角色；按人员与权限页面授权校验。

飞书成员与本地账号共用授权，本地账号不继承部门角色。
"""

from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import audit_dao, department_dao, directory_preview_dao, sync_run_dao, user_dao
from ..mapper.sync_run_mapper import sync_run, utc_text
from ..policy.department_policy import ancestors, subtree
from ..policy.directory_display_policy import covered_departments, directory_groups, display_group_users
from ..policy.login_policy import member_actor, member_id
from ..policy.role_policy import ROLES, can_manage_access, effective_roles, ordered, unknown_roles
from ..policy.user_business_policy import business_profile
from ..policy.user_deletion_policy import OUT_OF_SCOPE, deletion_action
from ..policy.workspace_policy import FINANCE
from ..vo.access_vo import AccessOverview
from .access_reader import load_index, roles_for
from .user_access_preview import evaluate
from .user_business_service import apply_business


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _directory_scope(index, scopes):
    active = [row for row in index.by_id.values() if row["active"]]
    parents = {row["open_department_id"]: row["parent_open_id"] for row in active}
    covered = subtree([row["open_department_id"] for row in active if row["id"] in scopes], parents)
    return {row["id"] for row in active if row["open_department_id"] in covered}


def _check_roles(roles):
    invalid = unknown_roles(roles)
    if invalid:
        raise ApiError(400, f"未知角色：{'、'.join(invalid)}")
    return ordered(roles)


class AccessService:
    def __init__(self, engine, identity, feishu):
        self.engine, self.identity, self.feishu = engine, identity, feishu

    def overview(self, actor):
        can_delete = can_manage_access(self.identity.require_manage(actor))
        try:
            with self.engine.connect() as connection:
                index = load_index(connection)
                scopes = department_dao.scope_ids(connection)
                explicit_users = directory_preview_dao.user_ids(connection)
                users = user_dao.all_users(connection, include_local=True)
                memberships = user_dao.departments_by_user(connection)
                personal = user_dao.roles_by_user(connection)
                last_run = sync_run_dao.latest(connection)
        except SQLAlchemyError:
            raise ApiError(503, "人员与权限读取失败，请检查业务数据库") from None
        covered = _directory_scope(index, scopes)
        departments = sorted(
            (
                {
                    "id": row["id"],
                    "openDepartmentId": row["open_department_id"],
                    "name": row["name"],
                    "path": index.path(row["id"]),
                    "inScope": row["id"] in scopes,
                    "covered": row["id"] in covered,
                    "roles": ordered(index.roles_by_department.get(row["id"], set())),
                }
                for row in index.by_id.values()
                if row["active"]
            ),
            key=lambda item: item["path"],
        )
        imported_department_ids = set()
        for user in users:
            for pk in memberships.get(user["id"], set()):
                row = index.by_id.get(pk)
                if row:
                    imported_department_ids.update(ancestors(row["open_department_id"], index.parent_of))
        people = []
        _, business_departments = covered_departments(index.by_id.values())
        for user in users:
            department_ids = memberships.get(user["id"], set())
            scoped = (
                bool(user["local_username"])
                or user["user_id"] in explicit_users
                or bool(department_ids & covered)
            )
            effective = roles_for(index, user, department_ids, personal.get(user["id"], set()))
            business = business_profile(user, department_ids, business_departments)
            people.append(
                {
                    "id": user["id"],
                    "name": user["name"],
                    "localUsername": user["local_username"],
                    "temporaryUntil": utc_text(user["temporary_until"]),
                    "resetRevision": user["credential_revision"]
                    if can_delete and user["local_username"] and actor != member_actor(user)
                    else None,
                    "departments": sorted(index.path(item) for item in department_ids),
                    "active": bool(user["active"] and scoped and user["enabled"] and effective),
                    "enabled": user["enabled"],
                    "directoryActive": bool(user["active"] and scoped),
                    "inactiveReason": (OUT_OF_SCOPE if not scoped else user["inactive_reason"])
                    or ("尚未启用" if not user["enabled"] else "尚未分配角色" if not effective else None),
                    "deletion": deletion_action(user, scoped, actor) if can_delete else None,
                    "customRoles": user["custom_roles"],
                    "personalRoles": ordered(personal.get(user["id"], set())),
                    "roles": effective,
                    "lastLoginAt": utc_text(user["last_login_at"]),
                    "dutyType": business["dutyType"],
                    "dutyLabel": business["dutyLabel"],
                    "accessLines": user["access_lines"],
                    "businessLines": business["businessLines"],
                    "purchaseBusinessLines": business["businessLines"]
                    if business["dutyType"] == "purchase"
                    else [],
                    "financeBusinessLines": business["businessLines"]
                    if business["dutyType"] == "finance"
                    else [],
                }
            )
        return AccessOverview(
            feishuConfigured=self.feishu.configured,
            canCreateAccount=can_delete,
            roles=[{"code": code, "label": label} for code, label in ROLES.items()],
            departments=departments,
            importedDepartments=[
                item for item in departments if item["openDepartmentId"] in imported_department_ids
            ],
            directoryGroups=directory_groups(index.by_id.values()),
            users=people,
            lastSync=sync_run(last_run),
        )

    def last_sync(self):
        try:
            with self.engine.connect() as connection:
                return sync_run(sync_run_dao.latest(connection))
        except SQLAlchemyError:
            raise ApiError(503, "同步记录读取失败，请检查业务数据库") from None

    def list_users(self, actor, query, department_id, page, directory_group=None):
        overview = self.overview(actor)
        users = overview.users
        if directory_group == "local":
            users = [u for u in users if u.localUsername]
        elif department_id is not None or directory_group is not None:
            with self.engine.connect() as connection:
                index = load_index(connection)
                root = index.by_id.get(department_id)
                covered = subtree([root["open_department_id"]], index.parent_of) if root else set()
                ids = {d["id"] for d in index.by_id.values() if d["open_department_id"] in covered}
                memberships = user_dao.departments_by_user(connection)
            if directory_group is not None:
                users = display_group_users(users, memberships, index.by_id.values(), directory_group)
            if department_id is not None:
                users = [u for u in users if ids.intersection(memberships.get(u.id, set()))]
        users = [
            u
            for u in users
            if query.strip().casefold() in u.name.casefold()
            or query.strip().casefold() in (u.localUsername or "")
        ]
        return {
            "items": users[(page - 1) * 50 : page * 50],
            "total": len(users),
            "page": page,
            "pageSize": 50,
            "pageCount": max(1, (len(users) + 49) // 50),
        }

    def set_scopes(self, department_ids, actor):
        self.identity.require_manage(actor)
        wanted = set(department_ids)

        def apply(connection, now):
            known = {row["id"] for row in department_dao.all_departments(connection) if row["active"]}
            missing = wanted - known
            if missing:
                raise ApiError(400, "所选部门不存在或已不在飞书通讯录范围内，请先同步飞书部门")
            before = sorted(department_dao.scope_ids(connection))
            department_dao.replace_scopes(connection, wanted, actor, now)
            audit_dao.add(connection, actor, "scope", None, {"before": before, "after": sorted(wanted)}, now)

        self._write(apply, actor)

    def set_department_roles(self, department_id, roles, actor):
        self.identity.require_manage(actor)
        roles = _check_roles(roles)

        def apply(connection, now):
            if department_id not in {row["id"] for row in department_dao.all_departments(connection)}:
                raise ApiError(404, "部门不存在，请先同步飞书部门")
            before = ordered(department_dao.roles_by_department(connection).get(department_id, set()))
            self._protect_roles(actor, before, roles)
            department_dao.replace_roles(connection, department_id, roles, actor, now)
            audit_dao.add(
                connection,
                actor,
                "department_roles",
                str(department_id),
                {"before": before, "after": roles},
                now,
            )

        self._write(apply, actor)

    def _protect_roles(self, actor, before, after):
        if FINANCE.intersection(before) != FINANCE.intersection(after):
            self.identity.require_admin(actor, message="仅系统管理员可变更系统管理员或跨端财务角色")

    def _protect_member(self, actor, user, before, roles, preview, enabled):
        if user.get("local_username"):
            self.identity.require_admin(actor, message="仅系统管理员可调整本地账号")
        # 也核验个人角色，避免把暂时继承的敏感权限固化为个人授权。
        self._protect_roles(actor, before["roles"], roles)
        current = effective_roles(preview.inheritedRoles, before["roles"], user["custom_roles"])
        self._protect_roles(actor, current, preview.roles)
        if enabled != user["enabled"] and FINANCE.intersection(preview.roles):
            self.identity.require_admin(actor, message="仅系统管理员可启停系统管理员或跨端财务账号")

    def set_user_roles(self, user_pk, roles, custom, actor):
        self.identity.require_manage(actor)
        roles = _check_roles(roles)

        def apply(connection, now):
            user = user_dao.get(connection, user_pk, lock=True)
            if user is None:
                raise ApiError(404, "人员不存在，请先同步飞书成员")
            before = {
                "roles": ordered(user_dao.roles_by_user(connection, [user_pk]).get(user_pk, set())),
                "custom": user["custom_roles"],
            }
            self._protect_member(
                actor, user, before, roles, evaluate(connection, user, roles, custom), user["enabled"]
            )
            user_dao.replace_roles(connection, user_pk, roles, custom, actor, now)
            audit_dao.add(
                connection,
                actor,
                "user_roles",
                str(user_pk),
                {"before": before, "after": {"roles": roles, "custom": custom}},
                now,
            )

        self._write(apply, actor)

    def _write(self, apply, actor, *, authorize=None):
        try:
            with transaction(self.engine, "identity") as connection:
                (authorize or self.identity.require_manage)(actor)
                return apply(connection, _now())
        except IntegrityError:
            raise ApiError(409, "权限正在被同时修改，请刷新后重试") from None
        except SQLAlchemyError:
            raise ApiError(503, "权限保存失败，请检查业务数据库") from None

    def delete_user(self, user_pk, request_id, actor):
        def authorize(operator):
            self.identity.require_admin(operator, message="只有系统管理员可以删除成员")

        authorize(actor)

        def apply(connection, now):
            target = str(user_pk)
            user = user_dao.get(connection, user_pk, lock=True)
            if user is None:
                previous = audit_dao.latest_detail(connection, "user_delete", target, actor)
                if previous and previous["requestId"] == request_id:
                    return
                raise ApiError(404, "成员不存在或已删除，请刷新列表")
            departments = user_dao.departments_by_user(connection, [user_pk]).get(user_pk, set())
            covered = _directory_scope(load_index(connection), department_dao.scope_ids(connection))
            scoped = (
                bool(user["local_username"])
                or user["user_id"] in directory_preview_dao.user_ids(connection)
                or bool(departments & covered)
            )
            action = deletion_action(user, scoped, actor)
            if not action["allowed"]:
                raise ApiError(409, action["reason"] + "，请刷新列表")
            if request_id != action["requestId"]:
                raise ApiError(409, "成员信息已变化，请刷新列表后重新确认删除")
            detail = {
                "requestId": request_id,
                "enabled": user["enabled"],
                "customRoles": user["custom_roles"],
                "roles": ordered(user_dao.roles_by_user(connection, [user_pk]).get(user_pk, set())),
                "businessLines": user["business_lines"],
                "accessLines": user["access_lines"],
            }
            user_dao.replace_roles(connection, user_pk, [], False, actor, now)
            user_dao.mark_deleted(connection, user_pk, now)
            audit_dao.add(connection, actor, "user_delete", target, detail, now)
            return member_actor(user)

        target = self._write(apply, actor, authorize=authorize)
        if target is not None:
            self.identity.revoke_sessions(target)

    def set_user_access(
        self,
        user_pk,
        roles,
        custom,
        enabled,
        actor,
        version=None,
        business=None,
        access_lines=None,
        access_revision=None,
    ):
        self.identity.require_manage(actor)
        roles = _check_roles(roles)

        def apply(connection, now):
            user = user_dao.get(connection, user_pk, lock=True)
            if user is None:
                raise ApiError(404, "人员不存在，请先同步飞书成员")
            preview = evaluate(connection, user, roles, custom)
            if version is not None and version != preview.version:
                raise ApiError(409, "成员或角色权限已变化，请重新读取成员后再保存")
            before = {
                "enabled": user["enabled"],
                "customRoles": user["custom_roles"],
                "roles": ordered(user_dao.roles_by_user(connection, [user_pk]).get(user_pk, set())),
            }
            self._protect_member(actor, user, before, roles, preview, enabled)
            if enabled and not preview.canEnable:
                raise ApiError(400, "启用前须确认人员在同步范围内、在职且至少有一个生效角色")
            if user["user_id"] == member_id(actor) and (
                not enabled or not any(page.code == "access" for page in preview.pages)
            ):
                raise ApiError(400, "不能停用当前账号或移除自身人员管理权限，请由其他有权限成员操作")
            before["accessLines"] = user["access_lines"]
            lines = user["access_lines"] if access_lines is None else sorted(access_lines)
            if access_lines is not None and access_revision != user["access_revision"]:
                raise ApiError(409, "业务访问范围已变化，请重新读取成员后再保存")
            if lines != user["access_lines"]:
                self.identity.require_admin(actor, message="仅系统管理员可变更业务访问范围")
                if user["user_id"] == member_id(actor):
                    raise ApiError(403, "请由其他管理员调整自己的业务访问范围")
                user_dao.set_access_lines(connection, user_pk, lines, now)
            if business is not None:
                apply_business(connection, user, business, actor, now, allow_unchanged=True)
            user_dao.replace_roles(connection, user_pk, roles, custom, actor, now)
            user_dao.set_enabled(connection, user_pk, enabled, now)
            if user["local_username"] and not enabled:
                user_dao.invalidate_credentials(connection, user_pk)
            audit_dao.add(
                connection,
                actor,
                "user_access",
                str(user_pk),
                {
                    "before": before,
                    "after": {
                        "enabled": enabled,
                        "customRoles": custom,
                        "roles": roles,
                        "accessLines": lines,
                    },
                },
                now,
            )

        self._write(apply, actor)
