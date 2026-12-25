import {
  Alert,
  Badge,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  SegmentBar,
  type Tone,
} from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import { dateTime } from "../../../shared/format/time";
import { parentLabel, subsidiaryLabel } from "../bill-labels";
import type { BillUsageLine, TaskDetail } from "../types";

const TONES: Record<BillUsageLine["result"], Tone> = {
  pending: "warning",
  executing: "info",
  not_written: "neutral",
  updated: "success",
  not_updated: "danger",
  unknown: "danger",
};
const FIELDS = [
  { key: "billed", label: "已开票金额" },
  { key: "remaining", label: "剩余开票金额" },
] as const;
type Field = (typeof FIELDS)[number]["key"];

const failed = (bill: BillUsageLine) => bill.result === "not_updated" || bill.result === "unknown";
const current = (bill: BillUsageLine, field: Field) =>
  bill.current[field] ? money(bill.current[field]) : "待核实";

// 当前金额下方说明写入前后的变化；待核实时只给应有金额，不推断 NS 现值。
function note(bill: BillUsageLine, field: Field) {
  if (bill.result === "updated")
    return field === "billed" ? `本次增加 ${money(bill.amount)}` : `写入前 ${money(bill.before.remaining)}`;
  if (bill.result === "not_written") return "本次未写入";
  return `${failed(bill) ? "应为" : "写入后变为"} ${money(bill.after[field])}`;
}

function Figures({ bill }: { bill: BillUsageLine }) {
  const written = bill.result === "updated";
  return (
    <>
      <dl className="wb-figures">
        <div>
          <dt>账单金额</dt>
          <dd>{money(bill.total)}</dd>
          <dd className="wb-figures__note">应向供应商收票的总额</dd>
        </div>
        {FIELDS.map(({ key, label }) => (
          <div key={key} data-field={key}>
            <dt>{label}</dt>
            <dd>{current(bill, key)}</dd>
            <dd className="wb-figures__note" data-failed={failed(bill) || undefined}>
              {note(bill, key)}
            </dd>
          </div>
        ))}
      </dl>
      <SegmentBar
        label={`账单 ${bill.billNumber} 的开票占比`}
        segments={[
          // 首次开票的账单没有此前金额，不列空段。
          ...(bill.before.billed === "0.00"
            ? []
            : [
                {
                  key: "before",
                  label: "此前已开票",
                  text: money(bill.before.billed),
                  width: bill.beforePercent,
                  tone: "strong" as const,
                },
              ]),
          {
            key: "amount",
            label: written ? "本次已开票" : "本次开票",
            text: money(bill.amount),
            width: bill.amountPercent,
            tone: "soft",
          },
        ]}
        rest={{ label: "本次后剩余", text: money(bill.after.remaining) }}
      />
    </>
  );
}

/** 账单开票情况：单张账单突出三个金额，多张账单逐行对照。金额、占比与结果均由后端给出。 */
export function BillUsage({ task }: { task: TaskDetail }) {
  const bills = task.billUsage;
  if (!bills.length) return null;
  const [first] = bills;
  const single = bills.length === 1;
  return (
    <Card>
      <CardHeader
        title={single ? `账单 ${first.billNumber} 的开票情况` : `${bills.length} 张账单的开票情况`}
        description={
          single
            ? `${subsidiaryLabel(first.subsidiaryName)} · 母采购单 ${parentLabel(first.purchaseOrderNo)} · 单位：元`
            : "单位：元"
        }
        actions={single ? <Badge tone={TONES[first.result]}>{first.resultLabel}</Badge> : undefined}
      />
      <CardContent flush={!single}>
        {single ? (
          <Figures bill={first} />
        ) : (
          <DataTable
            label="账单开票情况"
            rows={bills}
            rowKey={(row) => row.billId}
            minWidth={760}
            columns={[
              {
                key: "bill",
                header: "NS 账单",
                width: "22%",
                render: (row) => (
                  <>
                    {row.billNumber}
                    <span className="wb-secondary">{parentLabel(row.purchaseOrderNo)}</span>
                  </>
                ),
              },
              { key: "total", header: "账单金额", align: "right", render: (row) => money(row.total) },
              { key: "amount", header: "本次开票", align: "right", render: (row) => money(row.amount) },
              ...FIELDS.map(({ key, label }) => ({
                key,
                header: label,
                align: "right" as const,
                width: "19%",
                render: (row: BillUsageLine) => (
                  <>
                    <strong>{current(row, key)}</strong>
                    <span className="wb-secondary">{note(row, key)}</span>
                  </>
                ),
              })),
              {
                key: "result",
                header: "结果",
                width: "12%",
                render: (row) => <Badge tone={TONES[row.result]}>{row.resultLabel}</Badge>,
              },
            ]}
          />
        )}
      </CardContent>
      <CardContent className="wb-usage-notes">
        {bills
          .filter((bill) => !bill.consistent)
          .map((bill) => (
            <Alert key={bill.billId} tone="warning" title={`账单 ${bill.billNumber} 的累计与明细不一致`}>
              写入前累计已开票 {money(bill.before.billed)} 元，明细合计 {money(bill.detailsTotal)} 元，差额{" "}
              {money(bill.difference)} 元。原有差额保持不变，不会被本次回写修正。
            </Alert>
          ))}
        <p className="wb-secondary">
          写入前金额为 {dateTime(task.candidates?.readCompletedAt)} 查询 NS 的结果，之后如有变化以 NS 为准。
        </p>
      </CardContent>
    </Card>
  );
}
