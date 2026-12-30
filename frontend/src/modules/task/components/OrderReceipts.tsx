import type { ReactNode } from "react";
import { Alert, Badge, Button, EmptyState, type Tone } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import type { OrderReceiptStatus, TaskInvoiceFile, TaskInvoiceOrder } from "../types/invoice-file";
import type { TaskDetail } from "../types/task";
import { formatTime } from "./format";
import { InvoiceFilePreview } from "./InvoiceFilePreview";
import "./order-receipts.css";

// 收票结论由后端判定，这里只对应颜色：蓝=等供应商，紫=部分收票，绿=收齐，橙=需处理，灰=不再跟进
const RECEIPT_TONES: Record<OrderReceiptStatus, Tone> = {
  "": "neutral",
  open: "info",
  partial: "progress",
  received: "success",
  closed: "neutral",
  review: "warning",
  superseded: "neutral",
};

/** 发票比对节点：每张子采购单一块，金额、收票结论、对应发票和原文件放在一起核对。 */
export function OrderReceipts({
  detail,
  uploadAction,
  onNotification,
}: {
  detail: TaskDetail;
  uploadAction?: ReactNode;
  onNotification: () => void;
}) {
  const { task, invoiceFiles: files, compare } = detail;
  const orders = files?.orders ?? [];
  // 合并办理时各报关单进度可能不同，逐单标出原任务状态
  const members = new Map(detail.grouped ? detail.memberTasks?.map((row) => [row.id, row.statusLabel]) : []);
  return (
    <section className="it-orders" aria-labelledby="it-orders-title">
      {!compare.allowed && <Alert tone="warning">{compare.reason}</Alert>}
      <div className="it-orders__bar">
        <h3 id="it-orders-title">按子采购单核对</h3>
        <Badge tone={!files?.items.length ? "neutral" : files.pendingCount ? "warning" : "success"}>
          {files?.items.length ? `发票文件 ${files.summary}` : files?.summary || "归档状态待获取"}
        </Badge>
        <div className="it-orders__actions">
          <Button size="sm" variant="ghost" onClick={onNotification}>
            查看通知与催票
          </Button>
          {uploadAction}
        </div>
      </div>
      {files && (!files.upload.allowed || files.pendingCount > 0) && (
        <p className="it-help">
          {files.upload.allowed
            ? `尚缺 ${files.pendingCount} 份发票文件，补传时文件名需包含发票号码。`
            : files.upload.reason}
        </p>
      )}
      {orders.length ? (
        <ul className="it-orders__list">
          {orders.map((order) => (
            <OrderBlock
              key={`${order.taskId}:${order.recordNumber}:${order.orderId}`}
              order={order}
              taskStatus={members.get(order.taskId ?? "")}
            />
          ))}
        </ul>
      ) : (
        <EmptyState
          title={files ? "暂无子采购单" : "收票情况待获取"}
          description={files ? "此任务没有子采购订单。" : "请刷新任务详情后重试。"}
        />
      )}
      {orders.length > 1 && (
        <div className="it-orders__total">
          <strong>合计</strong>
          <Amounts row={task} />
        </div>
      )}
      <p className="it-help">已收金额由比对通过的发票自动汇总，不能手工修改。</p>
    </section>
  );
}

function amount(value: string | null | undefined, currency?: string) {
  return value ? `${money(value)} ${currency || "币种待核实"}` : "金额待确认";
}

function Amounts({
  row,
}: {
  row: Pick<TaskInvoiceOrder, "expectedAmount" | "receivedAmount" | "outstandingAmount" | "currency">;
}) {
  return (
    <dl className="it-orders__amounts">
      <div>
        <dt>应开</dt>
        <dd>{amount(row.expectedAmount, row.currency)}</dd>
      </div>
      <div>
        <dt>已收</dt>
        <dd>{amount(row.receivedAmount, row.currency)}</dd>
      </div>
      <div>
        <dt>待收</dt>
        <dd>{amount(row.outstandingAmount, row.currency)}</dd>
      </div>
    </dl>
  );
}

function OrderBlock({ order, taskStatus }: { order: TaskInvoiceOrder; taskStatus?: string }) {
  return (
    <li className="it-order">
      <div className="it-order__head">
        <div className="it-order__name">
          <strong>{order.orderNumber || "子采购单号待获取"}</strong>
          <span>
            报关单 {order.recordNumber || "待补充"}
            {taskStatus && ` · ${taskStatus}`}
          </span>
        </div>
        <Amounts row={order} />
        <Badge tone={RECEIPT_TONES[order.receiptStatus ?? ""]}>
          {order.receiptStatusLabel || "收票状态待获取"}
        </Badge>
      </div>
      {order.invoices.length ? (
        <ul className="it-order__invoices" aria-label={`${order.orderNumber} 对应的进项发票`}>
          {order.invoices.map((invoice) => (
            <InvoiceRow key={invoice.invoiceId} invoice={invoice} />
          ))}
        </ul>
      ) : (
        <p className="it-order__empty">还没有比对通过的发票</p>
      )}
    </li>
  );
}

function InvoiceRow({ invoice }: { invoice: TaskInvoiceFile }) {
  const shared = invoice.orderNumbers.length > 1;
  return (
    <li className="it-invoice">
      <div className="it-invoice__cell">
        <span className="it-invoice__label">发票号码</span>
        <strong>{invoice.invoiceNumber}</strong>
        <span>{invoice.invoiceDate ? `${invoice.invoiceDate} 开票` : "开票日期未提供"}</span>
      </div>
      <div className="it-invoice__cell">
        <span className="it-invoice__label">票面价税合计</span>
        <span className="it-invoice__amount">{amount(invoice.amount, invoice.currency)}</span>
        {shared && <span>一票对应 {invoice.orderNumbers.length} 张子采购单</span>}
      </div>
      <div className="it-invoice__cell">
        <span className="it-invoice__label">发票文件</span>
        <span>
          <Badge tone={invoice.uploaded ? "success" : "warning"}>
            {invoice.uploaded ? "已归档" : "缺文件"}
          </Badge>
        </span>
        {invoice.uploadedAt && (
          <span>
            {invoice.uploadedBy} · {formatTime(invoice.uploadedAt)}
          </span>
        )}
      </div>
      <div className="it-invoice__action">
        <InvoiceFilePreview invoice={invoice} />
      </div>
      {invoice.archivePath && (
        <details className="it-invoice__path">
          <summary>归档位置</summary>
          <p>{invoice.archivePath}</p>
        </details>
      )}
    </li>
  );
}
