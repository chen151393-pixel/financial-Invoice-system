"""人员财务及采购业务分工，不返回或修改页面授权。"""

from backend.core.dto import StrictModel


class BusinessDuty(StrictModel):
    lines: list[str]
    allowed: bool
    reason: str


class UserBusinessDetail(StrictModel):
    userId: int
    name: str
    revision: int
    dutyType: str | None
    dutyLabel: str
    businessLines: list[str]
    allowed: bool
    reason: str
    purchase: BusinessDuty
    finance: BusinessDuty
