"""人工操作视图按完整时间与原事件顺序编号，再倒序展示。"""

from datetime import datetime

from ..policy.task_history_policy import operations
from ..vo.task_history_vo import TaskHistoryRecord
from .task_mapper import events


def ordered(records):
    def key(record):
        # 时间保留数据库微秒精度。同刻先获取合同，再记录状态；事件按递增主键判定先后。
        return (
            datetime.fromisoformat(record.at),
            record.kind == "event",
            tuple(int(value) for value in record.id.split(":")[1:]),
        )

    chronological = sorted(records, key=key)
    return [
        record.model_copy(update={"sequence": index})
        for index, record in reversed(list(enumerate(chronological, 1)))
    ]


def records(event_rows, actor_names, *, notifications=(), scopes=(), record_numbers=None):
    rows = operations(event_rows, notifications, scopes)
    record_numbers = record_numbers or {}
    history = [
        TaskHistoryRecord(
            id=f"event:{row['id']}",
            kind="event",
            at=event.at,
            label=event.label,
            actor=event.actor,
            actorName=actor_names.get(event.actor, event.actor),
            reason=(
                "、".join(
                    dict.fromkeys(
                        record_numbers[task_id]
                        for task_id in row["history_task_ids"]
                        if record_numbers.get(task_id)
                    )
                )
                + "："
                if record_numbers
                else ""
            )
            + event.reason,
        )
        for row, event in zip(rows, events(rows), strict=True)
    ]
    return ordered(history)
