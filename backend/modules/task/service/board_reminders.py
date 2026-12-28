"""开票跟进当前页的进项发票文件提醒；只读，不影响节点归类、计数与任务完结。"""

from ..mapper import document_mapper, invoice_file_mapper


def apply_invoice_file_reminders(connection, rows, facts, names, *, reader):
    """与任务详情共用归档判定和文案；只对当前页批量读取一次，不随全部筛选结果增加查询。"""
    if not rows:
        return
    found = reader(
        connection,
        sorted({line["purchase_line_id"] for row in rows for line in facts[row["id"]]["lines"]}),
        sorted({row["customs_declaration_id"] for row in rows if row["business_line"] == "trade"}),
        sorted({row["logistics_declaration_id"] for row in rows if row["business_line"] == "ecommerce"}),
    )
    for row in rows:
        fact = facts[row["id"]]
        files = invoice_file_mapper.section(
            invoice_file_mapper.items(found, row, fact["lines"], names, people={})
        )
        completion = document_mapper.with_reminders(
            fact["completion"], document_mapper.invoice_file_reminders(files)
        )
        fact["reminders"] = completion.reminders
        last = fact["steps"][-1]
        if last.state != "done":
            fact["steps"] = [
                *fact["steps"][:-1],
                last.model_copy(update={"description": completion.reason}),
            ]
