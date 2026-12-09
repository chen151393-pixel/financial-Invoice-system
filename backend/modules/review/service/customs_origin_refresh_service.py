"""物流整轮提交后，在发布方同一事务刷新受影响回执的归属和保存状态。"""

from functools import partial

from backend.modules.source.public import customs_origins_by_number, logistics_job_numbers

from ..dao import customs_receipt_dao
from .customs_receipt_service import REMATCH_BATCH, _now, _rematch_batch


def on_logistics_origins_changed(connection, event):
    numbers = logistics_job_numbers(connection, event.scope, event.job_id)
    reader = partial(customs_origins_by_number, logistics_scope=event.scope)
    for start in range(0, len(numbers), REMATCH_BATCH):
        ids = customs_receipt_dao.ids_by_numbers(connection, numbers[start : start + REMATCH_BATCH])
        _rematch_batch(connection, ids, _now(), only_changed=True, origin_reader=reader)
