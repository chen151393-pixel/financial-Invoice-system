import { DataTable, EmptyState } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import { parentLabel, subPurchaseLabel, subsidiaryLabel } from "../bill-labels";
import type { TaskDetail } from "../types";

/** 本次查询到的全部 NS 账单；查询结果不预留额度。 */
export function CandidateBills({ task }: { task: TaskDetail }) {
  const ecommerce = task.businessLine === "ecommerce";
  const bills = task.candidates?.purchaseOrders.flatMap((order) => order.bills) ?? [];
  if (!bills.length)
    return (
      <EmptyState
        title={task.candidates ? "未取得可用账单" : "尚未查询账单"}
        description={task.candidates?.purchaseOrders.map((order) => order.reason).join("；") || task.reason}
      />
    );
  return (
    <DataTable
      label="NS 账单查询结果"
      rows={bills}
      rowKey={(row) => row.billId}
      minWidth={900}
      columns={[
        {
          key: "bill",
          header: "NS 账单",
          width: "20%",
          render: (row) => (
            <>
              {row.billNumber}
              <span className="wb-secondary">{subsidiaryLabel(row.subsidiaryName)}</span>
            </>
          ),
        },
        { key: "parent", header: "母采购单", render: (row) => parentLabel(row.purchaseOrderNo) },
        {
          key: "subpo",
          header: "子采购单",
          render: (row) =>
            ecommerce && !row.subPurchaseOrderId ? "按马帮原 PO 核对" : subPurchaseLabel(row),
        },
        {
          key: "total",
          header: "账单金额",
          align: "right",
          render: (row) => money(row.totalInvoiceAmount),
        },
        {
          key: "received",
          header: "已开票金额",
          align: "right",
          render: (row) => money(row.receivedInvoiceAmount),
        },
        {
          key: "available",
          header: "剩余开票金额",
          align: "right",
          render: (row) => `${money(row.availableInvoiceAmount)} ${row.currency}`,
        },
        {
          key: "issues",
          header: "核实事项",
          render: (row) => row.issues.join("；") || (ecommerce ? "—" : "归属仍需核实"),
        },
      ]}
    />
  );
}
