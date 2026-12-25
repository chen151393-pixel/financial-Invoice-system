import { Badge, Button, DataTable } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import type { AllocationProgress, BillSplit, TaskDetail } from "../types";

interface Props {
  task: TaskDetail;
  selections: BillSplit[];
  progress?: AllocationProgress | null;
  onChange: (items: BillSplit[]) => void;
}

/** 按原 PO 填写每张账单的本次开票金额；已分配、待分配与错误原因均由后端试算。 */
export function EcommerceBillFields({ task, selections, onChange, progress }: Props) {
  const bills = new Map(
    task.candidates?.purchaseOrders.flatMap((po) => po.bills.map((bill) => [bill.billId, bill] as const)),
  );
  const rows = task.orders.map((order) => ({
    order,
    initial: task.allocationProgress?.groups.find((row) => row.orderKey === order.subPurchaseOrderId),
  }));
  // 需要人工填写的排在前面，已自动匹配的仅供核对。
  const manual = rows.filter((row) => !row.initial?.automaticBillId);
  const automatic = rows.filter((row) => row.initial?.automaticBillId);
  return [...manual, ...automatic].map(({ order, initial }) => {
    const orderKey = order.subPurchaseOrderId;
    const locked = initial?.automaticBillId;
    const summary = locked ? initial : progress?.groups.find((row) => row.orderKey === orderKey);
    const options = order.eligibleBillIds.flatMap((id) => bills.get(id) ?? []);
    const label = `${order.orderNo} / ${order.parentOrderNo}`;
    const amountOf = (billId: string) =>
      selections.find((line) => line.orderKey === orderKey && line.billId === billId)?.amount ?? "";
    function change(billId: string, amount: string) {
      const next = selections.filter((line) => line.orderKey !== orderKey || line.billId !== billId);
      // 清空金额即不使用该账单。
      if (amount.trim()) next.push({ orderKey, billId, amount });
      onChange(next);
    }
    return (
      <section className="wb-po-group" key={orderKey} aria-label={label}>
        <div className="wb-po-heading">
          <div>
            <strong>母采购单 {order.parentOrderNo}</strong>{" "}
            <Badge
              tone={
                summary?.reason
                  ? "danger"
                  : locked
                    ? "info"
                    : summary?.status === "已完成"
                      ? "success"
                      : "warning"
              }
            >
              {summary?.status ?? "核算中"}
            </Badge>
            <span className="wb-secondary">
              子采购单 {order.orderNo}
              {order.mabangId && ` · 马帮 ${order.mabangId}`}
              {locked && " · 只有一张可用账单，无需操作"}
            </span>
          </div>
          <dl className="wb-po-totals" aria-live="polite">
            <div>
              <dt>本次应开票</dt>
              <dd>{money(order.amount)}</dd>
            </div>
            <div>
              <dt>已分配</dt>
              <dd>{money(summary?.assigned)}</dd>
            </div>
            <div>
              <dt>待分配</dt>
              <dd>{money(summary?.remaining)}</dd>
            </div>
          </dl>
        </div>
        {summary?.reason && <p className="wb-po-error">{summary.reason}</p>}
        <DataTable
          label={`${label} 的可选账单`}
          rows={options}
          rowKey={(bill) => bill.billId}
          minWidth={760}
          columns={[
            { key: "bill", header: "NS 账单", render: (bill) => bill.billNumber },
            {
              key: "total",
              header: "账单金额（元）",
              align: "right",
              render: (bill) => money(bill.totalInvoiceAmount),
            },
            {
              key: "received",
              header: "已开票金额（元）",
              align: "right",
              render: (bill) => money(bill.receivedInvoiceAmount),
            },
            {
              key: "balance",
              header: "剩余开票金额（元）",
              align: "right",
              render: (bill) => <strong>{money(bill.availableInvoiceAmount)}</strong>,
            },
            {
              key: "amount",
              header: "本次开票金额（元）",
              align: "right",
              width: "28%",
              render: (bill) => {
                if (locked) return <strong>{money(order.amount)}</strong>;
                const amount = amountOf(bill.billId);
                return (
                  <div className="wb-po-amount">
                    {!amount && summary?.status === "待分配" && (
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`${bill.billNumber} 填入待分配金额`}
                        onClick={() => change(bill.billId, summary.remaining)}
                      >
                        填入待分配
                      </Button>
                    )}
                    <input
                      aria-label={`${label} ${bill.billNumber} 本次开票金额`}
                      type="text"
                      inputMode="decimal"
                      placeholder="0.00"
                      value={amount}
                      onChange={(event) => change(bill.billId, event.target.value)}
                    />
                  </div>
                );
              },
            },
          ]}
        />
      </section>
    );
  });
}
