"""通过模块门面核实来源身份，读取当前海关商品及子采购行关联。"""

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.modules.review.public import contract_customs_context
from backend.modules.source.public import declaration_refs_by_number, digest, snapshot


class ContractContextReader:
    def __init__(self, engine):
        self.engine = engine

    def read(self, account, ns_id, declaration_no):
        if not declaration_no:
            raise ApiError(409, "NS 报关单缺少海关编号，不能读取出口合同号")
        try:
            with self.engine.connect() as connection:
                refs = declaration_refs_by_number(connection, [declaration_no]).get(declaration_no, [])
                if len(refs) != 1 or (
                    refs[0]["ns_account"] != account or str(refs[0]["ns_internal_id"]) != str(ns_id)
                ):
                    raise ApiError(409, "海关编号对应的 NS 报关单不唯一或账套身份不一致")
                source = snapshot(connection, refs[0]["id"])
                if not source:
                    raise ApiError(409, "报关来源已失效，未生成采购合同")
                receipt = contract_customs_context(connection, declaration_no, source_sha256=digest(source))
        except SQLAlchemyError:
            raise ApiError(503, "海关出口合同号读取失败，请检查业务数据库") from None
        if not source or not receipt or receipt["ns_declaration_id"] != refs[0]["id"]:
            raise ApiError(409, "海关编号尚无匹配的当前回执，无法填写出口合同号")
        if not receipt["export_contract_no"]:
            raise ApiError(409, "当前海关回执缺少出口合同号，未生成采购合同")
        return {**receipt, "source": source}
