"""按业务线手工建档；不按同名合并或改写 NS 来源身份。"""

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

    def save(self, body, actor, business_line="ecommerce"):
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能维护供应商主档")
        if business_line not in ("trade", "ecommerce"):
            raise ApiError(400, "请选择外贸或电商业务归属")
        line = "外贸" if business_line == "trade" else "电商"
        normalized = normalize_name(body.name)
        if not normalized:
            raise ApiError(400, "请填写有效的供应商名称")
        now = datetime.now(UTC).replace(tzinfo=None)
        try:
            # 两条业务线的手工建档共用 source 模块锁，串行核实同名与编辑版本。
            with transaction(self.engine, "source") as connection:
                duplicate = supplier_dao.manual_named(connection, normalized, business_line)
                if duplicate and duplicate["id"] != body.supplierId:
                    raise ApiError(409, f"{line}供应商已存在，请查询后维护；不同业务线可使用同一名称")
                current = (
                    supplier_dao.manual_get(connection, body.supplierId, business_line)
                    if body.supplierId
                    else None
                )
                if body.supplierId and current is None:
                    raise ApiError(404, f"{line}手工供应商不存在，不能在这里修改其他业务线或 NS 同步的供应商")
                if body.revision != (current["revision"] if current else 0):
                    raise ApiError(409, "供应商主档已变化，请刷新后重新维护")
                row = supplier_dao.save_manual(
                    connection, body.supplierId, body.name, normalized, actor, now, business_line
                )
                return SupplierSaved(
                    supplierId=row["id"],
                    name=row["name"],
                    revision=row["revision"],
                    businessLine=business_line,
                )
        except SQLAlchemyError:
            raise ApiError(503, "供应商保存结果暂时无法确认，请刷新核实后再操作") from None
