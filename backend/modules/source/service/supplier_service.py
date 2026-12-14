"""按业务线维护供应商档案名称，保留独立的 NS 来源身份。"""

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
                current = (
                    supplier_dao.editable(connection, body.supplierId, business_line)
                    if body.supplierId
                    else None
                )
                if body.supplierId and current is None:
                    raise ApiError(404, f"{line}供应商不存在、已停用，或属于其他业务线")
                if body.revision != (current["revision"] if current else 0):
                    raise ApiError(409, "供应商主档已变化，请刷新后重新维护")
                if current and body.name == (current["display_name"] or current["name"]):
                    return SupplierSaved(
                        supplierId=current["id"],
                        name=body.name,
                        revision=current["revision"],
                        businessLine=business_line,
                    )
                if supplier_dao.name_exists(connection, normalized, business_line, except_id=body.supplierId):
                    raise ApiError(409, f"{line}供应商已存在，请查询后维护；不同业务线可使用同一名称")
                if current:
                    supplier_dao.rename(connection, current, body.name, normalized, actor, now)
                    supplier_id, revision = current["id"], current["revision"] + 1
                else:
                    supplier_id = supplier_dao.insert_manual(
                        connection, body.name, normalized, actor, now, business_line
                    )
                    revision = 1
                return SupplierSaved(
                    supplierId=supplier_id,
                    name=body.name,
                    revision=revision,
                    businessLine=business_line,
                )
        except SQLAlchemyError:
            raise ApiError(503, "供应商保存结果暂时无法确认，请刷新核实后再操作") from None
