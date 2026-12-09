import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  Dialog,
  EmptyState,
  Field,
  FilterBar,
  StatCard,
  StatGrid,
  Tabs,
  type Column,
  type Tone,
} from "../../../shared/components/ui";
import "./business-writeback-demo.css";

interface WritebackExample {
  id: string;
  reference: string;
  supplier: string;
  invoice: string;
  state: "pending" | "applied" | "unknown";
  label: string;
  reason: string;
  amount: string;
  target: string;
  tone: Tone;
}

// 电商不假设回写对象是母子采购或供应商账单；外贸也只是只读虚构样例。
const examples: Record<"trade" | "ecommerce", readonly WritebackExample[]> = {
  ecommerce: [
    {
      id: "ec-target-1",
      reference: "EC-20261206-0083",
      supplier: "禾木家居用品有限公司（演示归属）",
      invoice: "待确定",
      state: "pending",
      label: "待明确回写对象",
      reason: "需明确 NS 记录类型、字段、真实目标身份与触发时机，不能直接沿用外贸回写协议。",
      amount: "待明确",
      target: "尚未确定",
      tone: "warning",
    },
  ],
  trade: [
    {
      id: "trade-write-1",
      reference: "CD-DEMO-0081",
      supplier: "禾木家居用品有限公司",
      invoice: "DEMO-INVOICE-001",
      state: "pending",
      label: "待确认方案（样例）",
      reason: "虚构的账单分配预览，未查询或写入 NS。",
      amount: "12,800.00 元",
      target: "DEMO-BILL-001（虚构）",
      tone: "info",
    },
    {
      id: "trade-write-2",
      reference: "CD-DEMO-0082",
      supplier: "禾木家居用品有限公司",
      invoice: "DEMO-INVOICE-002",
      state: "unknown",
      label: "结果不明（样例）",
      reason: "仅演示结果不明的界面保护：实际业务须保留目标锁并人工核实，不直接重发。",
      amount: "7,600.00 元",
      target: "DEMO-BILL-002（虚构）",
      tone: "warning",
    },
  ],
};

export function BusinessWritebackDemo({ businessLine }: { businessLine: "trade" | "ecommerce" }) {
  const ecommerce = businessLine === "ecommerce";
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [state, setState] = useState<"all" | WritebackExample["state"]>("all");
  const [detail, setDetail] = useState<WritebackExample | null>(null);
  const rows = examples[businessLine].filter(
    (row) =>
      (state === "all" || row.state === state) &&
      `${row.supplier} ${row.reference} ${row.invoice}`.includes(submitted),
  );
  const columns: readonly Column<WritebackExample>[] = [
    { key: "source", header: "来源单号", render: (row) => row.reference },
    { key: "supplier", header: "供应商", render: (row) => row.supplier },
    { key: "invoice", header: "发票号码", render: (row) => row.invoice },
    { key: "target", header: "NS 回写目标", render: (row) => row.target },
    { key: "amount", header: "本次金额", align: "right", render: (row) => row.amount },
    { key: "state", header: "状态", render: (row) => <Badge tone={row.tone}>{row.label}</Badge> },
    {
      key: "action",
      header: "操作",
      render: (row) => (
        <Button variant="ghost" size="sm" onClick={() => setDetail(row)}>
          查看说明示例
        </Button>
      ),
    },
  ];
  return (
    <div className="business-writeback-demo">
      <Alert tone="info" title="NS 回写 · 只读布局示例">
        {ecommerce
          ? "电商 NS 回写对象和关联规则尚未确定。本页预留目标、预览和结果核实的位置，不要求补造采购单。"
          : "沿用现有方案确认、回写预览、执行和结果核实结构。以下均为虚构数据，无法执行写入。"}
      </Alert>
      <StatGrid min={180} label="回写样例概况">
        <StatCard
          glyph="待"
          label={ecommerce ? "目标协议" : "待确认方案"}
          value={ecommerce ? "待明确" : "1 条样例"}
          compact
          tone="warning"
        />
        <StatCard
          glyph="写"
          label="实际 NS 写入"
          value="未执行"
          note="此示例无写入能力"
          compact
          tone="neutral"
        />
        <StatCard
          glyph="核"
          label="结果核实"
          value={ecommerce ? "待接入" : "1 条未知样例"}
          note="未知结果不能盲目重发"
          compact
          tone="info"
        />
      </StatGrid>
      <Card>
        <CardHeader title="回写清单示例" description="查看回写对象、业务依据及允许操作的界面位置。" />
        <FilterBar
          embedded
          onSubmit={() => setSubmitted(query.trim())}
          actions={
            <>
              <Button type="submit" variant="primary">
                查询样例
              </Button>
              <Button
                onClick={() => {
                  setQuery("");
                  setSubmitted("");
                  setState("all");
                }}
              >
                重置
              </Button>
            </>
          }
        >
          <Field label="供应商 / 来源单号 / 发票号码" grow>
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="输入样例关键词"
            />
          </Field>
        </FilterBar>
        <div className="business-writeback-demo__tabs">
          <Tabs
            label="回写状态示例"
            value={state}
            onChange={setState}
            items={[
              { key: "all", label: "全部" },
              { key: "pending", label: "待处理" },
              { key: "unknown", label: "结果不明" },
            ]}
          />
        </div>
        {rows.length ? (
          <DataTable
            label="NS 回写清单样例"
            rows={rows}
            columns={columns}
            rowKey={(row) => row.id}
            minWidth={1180}
          />
        ) : (
          <EmptyState
            title="没有符合条件的回写样例"
            description="可调整状态或关键词。空结果不代表实际 NS 没有登记。"
          />
        )}
      </Card>
      {detail && (
        <Dialog
          title="NS 回写详情 · 示例"
          onClose={() => setDetail(null)}
          placement="right"
          className="business-writeback-demo__drawer"
        >
          <div className="business-writeback-demo__body">
            <Badge tone={detail.tone}>{detail.label}</Badge>
            <dl className="business-writeback-demo__facts">
              <div>
                <dt>来源单号</dt>
                <dd>{detail.reference}</dd>
              </div>
              <div>
                <dt>回写目标</dt>
                <dd>{detail.target}</dd>
              </div>
              <div>
                <dt>本次金额</dt>
                <dd>{detail.amount}</dd>
              </div>
            </dl>
            <Alert tone="warning">{detail.reason}</Alert>
            <Alert tone="info" title="保留现有写入保护">
              正式接入仍需核验当前 NS
              连接、真实目标与权限，保留不可变预览、目标锁、幂等和审计。结果不明必须先核实。
            </Alert>
            <Button disabled variant="primary">
              写入 NS（示例不执行）
            </Button>
            <Button onClick={() => setDetail(null)}>返回清单</Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
