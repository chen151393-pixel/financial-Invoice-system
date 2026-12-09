"""物流同步状态与安全展示；分页游标仅属于本轮查询。"""

PHASES = {"queued": "排队中", "running": "拉取中", "completed": "完整完成", "failed": "失败，未对账"}


def job_view(row):
    return {
        "requestId": row["request_id"],
        "protocol": row["protocol"],
        "protocolLabel": "两表最终版" if row["protocol"] == "customs-final-v2" else "旧回传轮次",
        "containerNo": row["container_no"],
        "phase": row["phase"],
        "statusLabel": PHASES[row["phase"]],
        "triggerLabel": "定时" if row["trigger_type"] == "schedule" else "手动",
        "pages": row["page_count"],
        "read": row["read_count"],
        "result": row["result"],
        "error": row["error"],
        "createdAt": row["created_at"].isoformat() + "Z",
        "finishedAt": row["finished_at"].isoformat() + "Z" if row["finished_at"] else None,
    }
