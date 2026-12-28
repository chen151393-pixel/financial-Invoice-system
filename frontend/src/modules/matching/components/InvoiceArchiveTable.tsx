import { Link } from "react-router";
import { matchingInvoicePath } from "../../../app/paths";
import { Badge, Button, DataTable, type Tone } from "../../../shared/components/ui";
import { dateTime } from "../../../shared/format/time";
import type { InvoiceArchiveRow } from "../types/invoice-archive";

const TONES: Record<string, Tone> = { failed: "danger", retrying: "warning", waiting: "info" };

export function InvoiceArchiveTable({
  rows,
  retrying,
  onRetry,
}: {
  rows: InvoiceArchiveRow[];
  /** 正在提交的任务编号；提交期间全部按钮禁用，避免重复操作。 */
  retrying: string;
  onRetry: (row: InvoiceArchiveRow) => void;
}) {
  return (
    <DataTable
      label="发票自动归档任务"
      rows={rows}
      rowKey={(row) => row.id}
      minWidth={980}
      columns={[
        {
          key: "invoice",
          header: "发票号码 / 销售方",
          width: "240px",
          render: (row) => (
            <div className="matching-cell">
              <Link className="matching-review-link" to={matchingInvoicePath(row.invoiceId)}>
                {row.number || "查看发票"}
              </Link>
              <small>{row.seller || "—"}</small>
            </div>
          ),
        },
        { key: "date", header: "开票日期", width: "105px", render: (row) => row.date ?? "—" },
        {
          key: "state",
          header: "状态",
          width: "130px",
          render: (row) => (
            <div className="matching-cell">
              <Badge tone={TONES[row.state] ?? "neutral"}>{row.stateLabel}</Badge>
              <small>已尝试 {row.attempts} 次</small>
            </div>
          ),
        },
        { key: "reason", header: "原因", render: (row) => row.reason || "—" },
        {
          key: "time",
          header: "最近处理 / 下次重试",
          width: "170px",
          render: (row) => (
            <div className="matching-cell">
              <span className="matching-nowrap">{dateTime(row.updatedAt)}</span>
              <small>{row.nextAttemptAt ? `下次 ${dateTime(row.nextAttemptAt)}` : "不再自动重试"}</small>
            </div>
          ),
        },
        {
          key: "action",
          header: "操作",
          width: "150px",
          render: (row) => (
            <div className="matching-cell">
              <Button
                size="sm"
                disabled={!row.retry.allowed || retrying !== ""}
                aria-label={`重新归档发票 ${row.number}`}
                onClick={() => onRetry(row)}
              >
                {retrying === row.id ? "提交中…" : "重新归档"}
              </Button>
              {!row.retry.allowed && <small>{row.retry.reason}</small>}
            </div>
          ),
        },
      ]}
    />
  );
}
