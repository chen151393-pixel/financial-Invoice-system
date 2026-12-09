"""来源系统决定业务归属；抬头、供应商名称不作为外贸/电商身份。"""

from backend.integrations.logistics.contract import FINAL_PROTOCOL

from ..dao import customs_origin_dao as dao
from .customs_number_reader import declaration_refs_by_number


def customs_origins_by_number(connection, numbers, *, logistics_scope=""):
    wanted = sorted({str(number).strip() for number in numbers if str(number or "").strip()})
    candidates = {}
    for number, heads in declaration_refs_by_number(connection, wanted).items():
        candidates[number] = [
            {"sourceSystem": "ns", "businessLine": "trade", "sourceLabel": "NS", "sourceId": head["id"]}
            for head in heads
        ]
    for start in range(0, len(wanted), 500):
        for head in dao.logistics_by_numbers(connection, wanted[start : start + 500], logistics_scope):
            candidates.setdefault(head["declaration_no"], []).append(
                {
                    "sourceSystem": "logistics" if head["protocol"] == FINAL_PROTOCOL else "logistics_legacy",
                    "businessLine": "ecommerce",
                    "sourceLabel": "物流系统",
                    "sourceId": head["id"],
                }
            )
    return {number: _origin(candidates.get(number, [])) for number in wanted}


def _origin(candidates):
    if len(candidates) == 1:
        if candidates[0]["sourceSystem"] == "logistics_legacy":
            return {"sourceSystem": "unresolved", "businessLine": "", "sourceLabel": "物流历史来源待核实", "sourceId": None, "sourceReason": "旧回传来源须人工核对新版身份关联，不能将尚未转换解释为撤销或重新开票"}
        return {**candidates[0], "sourceReason": ""}
    if candidates:
        return {
            "sourceSystem": "ambiguous",
            "businessLine": "",
            "sourceLabel": "来源待核实",
            "sourceId": None,
            "sourceReason": "同一报关单号存在多份 NS 或物流来源，不能仅凭抬头或供应商自动确定归属",
        }
    return {
        "sourceSystem": "unresolved",
        "businessLine": "",
        "sourceLabel": "未关联来源",
        "sourceId": None,
        "sourceReason": "尚未找到对应的有效报关来源",
    }


def logistics_job_numbers(connection, scope, job_id):
    """本轮出现、消失或更正资料关联的当前及历史报关号。"""
    return dao.logistics_job_numbers(connection, scope, job_id)
