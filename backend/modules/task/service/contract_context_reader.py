"""通过模块门面只读海关当前回执，按真实报关号核实合同的出口合同号。"""

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.modules.review.public import settlement_declarations
from backend.modules.source.public import declaration_refs_by_number


class ContractContextReader:
    def __init__(self, engine):
        self.engine = engine

    def numbers(self, account, ns_id, declaration_no):
        if not declaration_no:
            raise ApiError(409, "NS 报关单缺少海关编号，不能读取出口合同号")
        try:
            with self.engine.connect() as connection:
                refs = declaration_refs_by_number(connection, [declaration_no]).get(declaration_no, [])
                if len(refs) != 1 or (
                    refs[0]["ns_account"] != account or str(refs[0]["ns_internal_id"]) != str(ns_id)
                ):
                    raise ApiError(409, "海关编号对应的 NS 报关单不唯一或账套身份不一致")
                receipts = settlement_declarations(connection, numbers=[declaration_no])
        except SQLAlchemyError:
            raise ApiError(503, "海关出口合同号读取失败，请检查业务数据库") from None
        if len(receipts) != 1 or receipts[0]["ns_declaration_id"] != refs[0]["id"]:
            raise ApiError(409, "海关编号尚无匹配的当前回执，无法填写出口合同号")
        numbers = receipts[0]["sales_orders"]
        if not numbers:
            raise ApiError(409, "当前海关回执缺少出口合同号，未生成采购合同")
        return "、".join(numbers)
