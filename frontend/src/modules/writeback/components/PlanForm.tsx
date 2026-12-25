import { useRef, useState } from "react";
import { Alert, Button, Card, CardContent, CardHeader, Field } from "../../../shared/components/ui";
import { subsidiaryLabel } from "../bill-labels";
import { useAllocationProgress } from "../hooks/useAllocationProgress";
import { EcommerceBillFields } from "./EcommerceBillFields";
import type { BillSplit, ConfirmBody, TaskDetail } from "../types";

export function PlanForm({
  task,
  busy,
  error,
  onConfirm,
}: {
  task: TaskDetail;
  busy: boolean;
  error?: string;
  onConfirm: (body: ConfirmBody) => void;
}) {
  const ecommerce = task.businessLine === "ecommerce";
  const [splits, setSplits] = useState<BillSplit[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const progress = useAllocationProgress(task, splits);
  const canSubmit =
    confirmed && !busy && task.actions.confirm && (!ecommerce || progress.result?.allowed === true);
  const [selectedBills, setSelectedBills] = useState<Record<string, string>>({});
  const [evidence, setEvidence] = useState("");
  const requestId = useRef("");
  const bills = task.candidates?.purchaseOrders.flatMap((order) => order.bills) ?? [];
  return (
    <Card>
      <CardHeader
        title={ecommerce ? "分配本次开票金额" : "确认账单归属"}
        description={
          ecommerce
            ? "填写每张账单本次开多少，同一母采购单的合计须等于本次应开票金额。只有一张可用账单的已自动匹配。"
            : "每张子采购单选择一张账单；同一账单的金额汇总回写。"
        }
      />
      <CardContent>
        <form
          className="wb-plan-fields"
          onSubmit={(event) => {
            event.preventDefault();
            if (!canSubmit) return;
            requestId.current ||= crypto.randomUUID();
            onConfirm({
              requestId: requestId.current,
              revision: task.revision,
              confirmScope: true,
              evidence,
              ...(ecommerce
                ? {
                    billSplits: [
                      ...splits,
                      ...(progress.result?.groups.flatMap((group) =>
                        group.automaticBillId
                          ? [
                              {
                                orderKey: group.orderKey,
                                billId: group.automaticBillId,
                                amount: group.amount,
                              },
                            ]
                          : [],
                      ) ?? []),
                    ],
                  }
                : {
                    orders: task.orders.map(({ subPurchaseOrderId }) => ({
                      subPurchaseOrderId,
                      billId: selectedBills[subPurchaseOrderId] || "",
                    })),
                  }),
            });
          }}
        >
          <fieldset disabled={busy} className="wb-plan-fields">
            <legend className="ui-sr-only">账单分配明细</legend>
            {ecommerce ? (
              <EcommerceBillFields
                task={task}
                selections={splits}
                progress={progress.result}
                onChange={(next) => {
                  requestId.current = "";
                  setConfirmed(false);
                  setSplits(next);
                }}
              />
            ) : (
              task.orders.map((row) => (
                <div className="wb-plan-row" key={row.subPurchaseOrderId}>
                  <Field label="子采购单">
                    <input readOnly value={row.orderNo} />
                  </Field>
                  <Field label="目标账单">
                    <select
                      required
                      aria-label={`${row.orderNo} 的目标账单`}
                      value={selectedBills[row.subPurchaseOrderId] || ""}
                      onChange={(e) => {
                        requestId.current = "";
                        setSelectedBills((current) => ({
                          ...current,
                          [row.subPurchaseOrderId]: e.target.value,
                        }));
                      }}
                    >
                      <option value="">请选择账单</option>
                      {bills
                        .filter((bill) => row.eligibleBillIds.includes(bill.billId))
                        .map((bill) => (
                          <option key={bill.billId} value={bill.billId}>
                            {bill.billNumber} · {subsidiaryLabel(bill.subsidiaryName)}
                          </option>
                        ))}
                    </select>
                  </Field>
                  <Field label="含税金额（元）">
                    <input readOnly value={row.amount} />
                  </Field>
                </div>
              ))
            )}
            <Field label="公司与账单归属核实依据（选填）">
              <textarea
                maxLength={1000}
                rows={3}
                value={evidence}
                placeholder="可填写已核实的实际 NS 采购子公司、账单与子采购的归属及凭据"
                onChange={(e) => {
                  requestId.current = "";
                  setEvidence(e.target.value);
                }}
              />
            </Field>
            <label className="wb-check">
              <input
                type="checkbox"
                required
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
              />
              {ecommerce
                ? "已核对采购抬头、母采购单、对应账单和各张本次开票金额"
                : "已核实票面购买方对应的实际 NS 子公司，以及各账单和子采购的归属"}
            </label>
            {ecommerce && progress.error && (
              <Alert title="暂时无法核算金额" tone="warning">
                {progress.error}{" "}
                <Button type="button" onClick={progress.retry}>
                  重新核算
                </Button>
              </Alert>
            )}
            {ecommerce && progress.result && !progress.result.allowed && (
              <span role="status" className="wb-secondary">
                {progress.result.reason}
              </span>
            )}
            {error && <Alert title="操作未完成">{error}</Alert>}
            <Button variant="primary" type="submit" disabled={!canSubmit}>
              {ecommerce ? "下一步：核对金额" : "确认账单归属"}
            </Button>
          </fieldset>
        </form>
      </CardContent>
    </Card>
  );
}
