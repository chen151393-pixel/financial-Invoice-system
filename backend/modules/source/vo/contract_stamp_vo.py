"""采购合同印章维护页数据。"""

from datetime import datetime

from backend.core.dto import StrictModel


class ContractStamp(StrictModel):
    title: str
    revision: int
    updated_at: datetime


class ContractStampList(StrictModel):
    items: list[ContractStamp]
