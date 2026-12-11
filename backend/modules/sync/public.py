"""手动拉票事件；发票模块订阅后在发布方事务中保存。"""

from dataclasses import dataclass
from datetime import date

from backend.integrations.logistics.contract import FINAL_PROTOCOL


@dataclass(frozen=True)
class LogisticsDeclarationsFetched:
    scope: str
    job_id: int
    records: tuple[dict, ...]
    protocol: str = FINAL_PROTOCOL


@dataclass(frozen=True)
class LogisticsSnapshotCompleted:
    scope: str
    job_id: int
    container_no: str
    protocol: str = FINAL_PROTOCOL
    start_date: str | None = None
    end_date: str | None = None


@dataclass(frozen=True)
class LemonInvoicesFetched:
    scope: str
    request_id: str
    account: str
    start: date
    end: date
    records: tuple[dict, ...]
    business_types: tuple[str, ...]
    # 本次复核到的柠檬云账套名称；进项票的购买方即账套所属公司，上游列表不提供购买方。
    account_name: str = ""
