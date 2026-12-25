import { Alert, Card, CardContent, CardHeader, DataTable, Icon } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import { dateTime } from "../../../shared/format/time";
import type { TaskDetail } from "../types";
import { CandidateBills } from "./CandidateBills";

/** 本次开票明细：每张采购单写入哪张账单；匹配依据、商品明细与查询记录默认折叠。 */
export function AllocationDetails({ task }: { task: TaskDetail }) {
  const { plan, candidates } = task;
  const sources = new Map(task.orders.map((order) => [order.subPurchaseOrderId, order]));
  const rows = plan
    ? plan.orders.map((row) => {
        const source = sources.get(row.subPurchaseOrderId);
        return {
          key: `${row.subPurchaseOrderId}-${row.billId}`,
          orderNo: row.orderNo,
          parentOrderNo: row.parentOrderNo || source?.parentOrderNo,
          mabangId: source?.mabangId,
          bill: row.billNumber || "账单不在当前查询结果中",
          amount: row.amount,
        };
      })
    : task.orders.map((row) => ({
        key: row.subPurchaseOrderId,
        orderNo: row.orderNo,
        parentOrderNo: row.parentOrderNo,
        mabangId: row.mabangId,
        bill: "待匹配",
        amount: row.amount,
      }));
  return (
    <Card>
      <CardHeader
        title={task.state === "stale" && plan ? "历史冻结方案（当前不可用）" : "本次开票明细"}
        description={`发票含税 ${money(task.amount)} 元，按采购单列示`}
      />
      {task.tail && (
        <CardContent>
          <Alert tone="warning">
            票面比子采购单多 {money(task.tail.amount)} 元，已按尾差计入本次开票金额。审核说明：
            {task.tail.note}
          </Alert>
        </CardContent>
      )}
      <CardContent flush>
        <DataTable
          label="本次开票明细"
          rows={rows}
          rowKey={(row) => row.key}
          minWidth={580}
          columns={[
            { key: "order", header: "子采购单", render: (row) => row.orderNo },
            {
              key: "parent",
              header: "NS 母采购单",
              render: (row) => (
                <>
                  {row.parentOrderNo}
                  {row.mabangId && <span className="wb-secondary">马帮 {row.mabangId}</span>}
                </>
              ),
            },
            { key: "bill", header: "写入账单", render: (row) => row.bill },
            {
              key: "amount",
              header: "本次开票金额（元）",
              align: "right",
              render: (row) => money(row.amount),
            },
          ]}
        />
      </CardContent>
      <details className="wb-basis">
        <summary>
          <Icon name="chevronRight" />
          匹配依据与查询记录
        </summary>
        <div className="wb-basis__body">
          {plan && (
            <p>
              {plan.evidence || "未填写核实依据"}
              <span className="wb-secondary">
                {plan.confirmedByName || plan.confirmedBy} · {dateTime(plan.confirmedAt)}
              </span>
            </p>
          )}
          {task.orders.map((order) => (
            <div key={order.subPurchaseOrderId}>
              <strong>
                {order.orderNo}：{order.lineCount} 条明细
              </strong>
              <ul>
                {order.allocations.map((line) => (
                  <li key={line.allocationId}>
                    采购行 {line.purchaseLineId} · 分配 {line.allocationId} · {money(line.amount)} 元
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {plan && candidates && (
            <div>
              <strong>{dateTime(candidates.readCompletedAt)} 查询到的 NS 账单</strong>
              <CandidateBills task={task} />
            </div>
          )}
        </div>
      </details>
    </Card>
  );
}
