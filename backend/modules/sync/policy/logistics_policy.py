"""物流同步状态与安全展示；分页游标仅属于本轮查询。"""

DEFAULT_TIME = "02:00"
PHASES = {"queued": "排队中", "running": "拉取中", "completed": "完整完成", "failed": "失败，未对账"}


def job_view(row):
    is_final = row["protocol"] == "customs-final-v2"
    result = row["result"]
    if row["phase"] == "completed" and is_final and result is not None:
        # 失效资料未被本轮读到，开票诊断可与新增、更新或未变更重叠。
        result = {**result, "unchanged": max(0, row["read_count"] - result["created"] - result["updated"])}
    return {
        "requestId": row["request_id"],
        "protocol": row["protocol"],
        "protocolLabel": "两表最终版" if is_final else "旧回传轮次",
        "containerNo": row["container_no"],
        "startDate": row["start_date"],
        "endDate": row["end_date"],
        "phase": row["phase"],
        "statusLabel": "部分资料缺少开票来源"
        if row["phase"] == "completed" and result and result.get("invoicingFailed")
        else PHASES[row["phase"]],
        "triggerLabel": "定时" if row["trigger_type"] == "schedule" else "手动",
        "pages": row["page_count"],
        "read": row["read_count"],
        "result": result,
        "error": row["error"],
        "createdAt": row["created_at"].isoformat() + "Z",
        "finishedAt": row["finished_at"].isoformat() + "Z" if row["finished_at"] else None,
    }


def sync_view(row):
    """统一执行记录中的物流行：对齐 NS/柠檬云的字段口径，保留柜号等物流特有信息。

    物流的「消失」是来源对账结果，不等于同步失败，因此不计入失败数，单独随行展示。
    """
    view = job_view(row)
    result = view["result"] or {}
    return {
        "requestId": view["requestId"],
        "phase": view["phase"],
        "label": view["statusLabel"],
        "trigger": "schedule" if view["triggerLabel"] == "定时" else "manual",
        "startDate": view["startDate"],
        "endDate": view["endDate"],
        "createdAt": view["createdAt"],
        "finishedAt": view["finishedAt"],
        "message": view["error"] or "",
        "fetched": view["read"],
        "created": result.get("created", 0),
        "updated": result.get("updated", 0),
        "failed": result.get("invoicingFailed", 0),
        "containerNo": view["containerNo"],
        "protocolLabel": view["protocolLabel"],
        "pages": view["pages"],
        "missing": result.get("missing", 0),
    }
