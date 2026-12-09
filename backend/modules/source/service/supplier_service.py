"""电商供应商独立建档；不按同名合并 NS 身份，不改外贸主档。"""

from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.names import normalize_name
from backend.core.write_lock import transaction

from ..dao import supplier_dao
from ..vo.supplier_vo import SupplierSaved


class SupplierService:
    def __init__(self, engine):
        self.engine = engine

    def save(self, body, actor):
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能维护供应商主档")
        normalized = normalize_name(body.name)
        if not normalized:
            raise ApiError(400, "请填写有效的供应商名称")
        now = datetime.now(UTC).replace(tzinfo=None)
        try:
            # 所有电商手工建档共用 source 模块锁，串行核实同名与编辑版本。
            with transaction(self.engine, "source") as connection:
                duplicate = supplier_dao.manual_named(connection, normalized)
                if duplicate and duplicate["id"] != body.supplierId:
                    raise ApiError(409, "电商供应商已存在，请查询后维护；不同业务线可使用同一名称")
                current = supplier_dao.manual_get(connection, body.supplierId) if body.supplierId else None
                if body.supplierId and current is None:
                    raise ApiError(404, "电商供应商不存在，不能在这里修改外贸供应商")
                if body.revision != (current["revision"] if current else 0):
                    raise ApiError(409, "供应商主档已变化，请刷新后重新维护")
                row = supplier_dao.save_manual(connection, body.supplierId, body.name, normalized, actor, now)
                return SupplierSaved(supplierId=row["id"], name=row["name"], revision=row["revision"])
        except SQLAlchemyError:
            raise ApiError(503, "供应商保存结果暂时无法确认，请刷新核实后再操作") from None
