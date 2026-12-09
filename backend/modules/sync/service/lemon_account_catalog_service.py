"""人工账套目录：短事务内幂等导入，不修改绑定或上游授权。"""

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import lemon_account_dao as dao
from ..dto.lemon_account_dto import LemonAccountImport


class LemonAccountCatalogService:
    def __init__(self, engine, scope):
        self.engine, self.scope = engine, scope

    def titles(self):
        with self.engine.connect() as connection:
            return [
                {"id": row["asid"], "name": row["name"]} for row in dao.list_accounts(connection, self.scope)
            ]

    def import_accounts(self, body: LemonAccountImport, actor):
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 190:
            raise ApiError(422, "请提供有效的导入操作来源")
        result = {"created": 0, "updated": 0, "unchanged": 0}
        with transaction(self.engine, f"sync:lemon-accounts:{self.scope}") as connection:
            existing = {row["asid"]: row for row in dao.list_accounts(connection, self.scope)}
            for item in body.accounts:
                account = item.model_dump()
                previous = existing.get(item.asid)
                if previous is None:
                    dao.add(connection, self.scope, account, actor)
                    result["created"] += 1
                elif any(previous[key] != value for key, value in account.items()):
                    dao.change(connection, self.scope, account, actor)
                    result["updated"] += 1
                else:
                    result["unchanged"] += 1
        return result
