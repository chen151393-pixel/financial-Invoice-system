"""人工流转记录的精简口径；仅投影视图，不改写原始事件与通知版本。"""

from collections import defaultdict


def operations(event_rows, notifications, scopes):
    notices = {row["id"]: row for row in notifications}
    scope_by_notice = {
        (member["taskId"], member["notificationId"]): scope
        for scope in scopes
        for member in scope.get("members", [])
    }
    sent = defaultdict(list)
    for notice in notifications:
        if notice["status"] == "sent":
            sent[notice["task_id"]].append(notice)
    previous_drafts, grouped = {}, {}
    result = []
    for row in sorted(event_rows, key=lambda value: (value["occurred_at"], value["id"])):
        if row["event_type"] != "supplier_notice_scope":
            # 已有发送、失败或其他后续操作时，重新保存仍算一次真实操作。
            for scope in list(previous_drafts):
                if row["task_id"] in scope:
                    del previous_drafts[scope]
        actor = row["actor"]
        if not actor or actor == "system" or actor.startswith(("system:", "service:")):
            continue
        task_ids = [row["task_id"]]
        key = ("event", row["id"])
        if row["event_type"] == "supplier_notice_scope":
            members = (row.get("details") or {}).get("members", [])
            task_ids = sorted(member["taskId"] for member in members) or task_ids
            scope_key = tuple(task_ids)
            signature = draft_signature(members, notices)
            if signature is not None:
                current = (actor, signature)
                if previous_drafts.get(scope_key) == current:
                    continue
                previous_drafts[scope_key] = current
            else:
                previous_drafts.pop(scope_key, None)
        elif (
            row["event_type"] == "status_changed"
            and row["from_status"] == "notify_pending"
            and row["to_status"] == "awaiting_invoice"
        ):
            scope_key = sent_scope(row, sent[row["task_id"]], scope_by_notice)
            if scope_key is not None:
                key = ("sent", scope_key, actor, row["reason"])
            else:
                # 列表按组登记共用一个事务时间；不同微秒的独立操作绝不靠时间窗口猜测合并。
                key = ("sent_at", row["occurred_at"], actor, row["reason"])
        if key in grouped:
            grouped[key]["history_task_ids"].extend(task_ids)
        else:
            record = {**row, "history_task_ids": task_ids}
            grouped[key] = record
            result.append(record)
    return result


def draft_signature(members, notices):
    root = notices.get(members[0]["notificationId"]) if members else None
    if root is None:
        return None  # 缺少原版本证据时保留记录，不按相似文案猜测重复。
    # 合并保存将同一正文、群和员工写入全部成员；原任务页只装载自身版本，根版本足以核对内容。
    return tuple(root.get(field) or "" for field in ("chat_id", "recipient_name", "sender_name", "content"))


def sent_scope(row, notices, scopes):
    candidates = [
        notice
        for notice in notices
        if notice["sent_by"] == row["actor"]
        and notice["updated_at"] <= row["occurred_at"]
        and (
            notice["note"] == row["reason"]
            or (notice["channel"] == "wecom" and row["reason"].startswith("企微已确认目标群发送"))
        )
    ]
    if not candidates:
        return None
    notice = max(candidates, key=lambda value: (value["updated_at"], value["id"]))
    scope = scopes.get((row["task_id"], notice["id"]))
    if scope is None:
        return None
    # 固定通知范围、实际发送时间与渠道共同确定一次操作；不会把后来的再次通知折叠。
    return scope["notificationId"], notice["sent_at"], notice["channel"]
