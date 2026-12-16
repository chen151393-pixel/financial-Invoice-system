import { DataTable } from "../../../shared/components/ui";
import type { BillSplit, TaskDetail } from "../types";

interface Props {
  task: TaskDetail;
  selections: BillSplit[];
  onChange: (items: BillSplit[]) => void;
}

export function EcommerceBillFields({ task, selections, onChange }: Props) {
  const bills = new Map(
    task.candidates?.purchaseOrders.flatMap((po) => po.bills.map((bill) => [bill.billId, bill] as const)),
  );
  return task.orders.map((order) => {
    const orderKey = order.subPurchaseOrderId;
    const selected = selections.filter((line) => line.orderKey === orderKey);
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
          <strong>本次应分 {order.amount} 元</strong>
        </div>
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
                    disabled={!item}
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
