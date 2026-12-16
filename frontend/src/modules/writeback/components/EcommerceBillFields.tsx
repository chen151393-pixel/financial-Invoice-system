import { Badge, DataTable } from "../../../shared/components/ui";
import type { AllocationProgress, BillSplit, TaskDetail } from "../types";

interface Props {
  task: TaskDetail;
  selections: BillSplit[];
  progress?: AllocationProgress | null;
  onChange: (items: BillSplit[]) => void;
}

export function EcommerceBillFields({ task, selections, onChange, progress }: Props) {
  const bills = new Map(
    task.candidates?.purchaseOrders.flatMap((po) => po.bills.map((bill) => [bill.billId, bill] as const)),
  );
  return task.orders.map((order) => {
    const orderKey = order.subPurchaseOrderId;
    const initial = task.allocationProgress?.groups.find((row) => row.orderKey === orderKey);
    const automatic = initial?.automaticBillId;
    const summary = automatic ? initial : progress?.groups.find((row) => row.orderKey === orderKey);
    const selected = automatic
      ? [{ orderKey, billId: automatic, amount: order.amount }]
      : selections.filter((line) => line.orderKey === orderKey);
    const options = order.eligibleBillIds.flatMap((id) => bills.get(id) ?? []);
    const label = order.orderNo + " / " + order.parentOrderNo;
    function change(billId: string, amount: string | null) {
      const next = selections.filter((line) => line.orderKey !== orderKey || line.billId !== billId);
      if (amount !== null) next.push({ orderKey, billId, amount });
      onChange(next);
    }
    return (
      <section className="wb-po-group" key={orderKey} aria-label={label}>
        <div className="wb-po-heading">
          <div>
            <strong>{order.parentOrderNo}</strong>
            <span className="wb-secondary">
              子采购单 {order.orderNo}
              {order.mabangId && <> · 马帮 {order.mabangId}</>}
            </span>
          </div>
          <div className="wb-po-totals" aria-live="polite">
            <strong>应分 {order.amount} 元</strong>
            <span>已分 {summary ? summary.assigned + " 元" : "—"}</span>
            <span>剩余 {summary ? summary.remaining + " 元" : "—"}</span>
            <Badge
              tone={
                summary?.reason
                  ? "danger"
                  : automatic
                    ? "info"
                    : summary?.status === "已完成"
                      ? "success"
                      : "warning"
              }
            >
              {summary?.status ?? "待核算"}
            </Badge>
          </div>
        </div>
        {summary?.reason && <span className="wb-po-error">{summary.reason}</span>}
        <DataTable
          label={label + " 的可选账单"}
          rows={options}
          rowKey={(bill) => bill.billId}
          minWidth={480}
          columns={[
            {
              key: "select",
              header: "选择供应商账单",
              render: (bill) => (
                <label className="wb-check">
                  <input
                    type="checkbox"
                    aria-label={label + " 选择 " + bill.billNumber}
                    disabled={!!automatic}
                    checked={selected.some((line) => line.billId === bill.billId)}
                    onChange={(event) =>
                      change(bill.billId, event.target.checked ? (selected.length ? "" : order.amount) : null)
                    }
                  />
                  {bill.billNumber}
                </label>
              ),
            },
            {
              key: "balance",
              header: "可收金额（元）",
              align: "right",
              render: (bill) => bill.availableInvoiceAmount,
            },
            {
              key: "amount",
              header: "本次分配（元）",
              align: "right",
              render: (bill) => {
                const item = selected.find((line) => line.billId === bill.billId);
                return (
                  <input
                    aria-label={label + " " + bill.billNumber + " 分配金额"}
                    type="text"
                    inputMode="decimal"
                    disabled={!item || !!automatic}
                    required
                    placeholder={item ? "请输入金额" : "未选择"}
                    value={item?.amount ?? ""}
                    onChange={(event) => change(bill.billId, event.target.value)}
                  />
                );
              },
            },
          ]}
        />
      </section>
    );
  });
}
