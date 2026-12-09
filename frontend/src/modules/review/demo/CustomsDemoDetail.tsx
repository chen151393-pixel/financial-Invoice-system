import { Alert, Badge, Button, DataTable, Dialog, type Column } from "../../../shared/components/ui";
import type { ComparisonLine, CustomsDemoRecord } from "./customs-demo-types";

const columns: readonly Column<ComparisonLine>[] = [
  {
    key: "source",
    header: "数据来源",
    width: "14%",
    render: (row) => (
      <Badge tone={row.isReceipt ? "info" : "neutral"} dot={false}>
        {row.source}
      </Badge>
    ),
  },
  {
    key: "item",
    header: "商品名称 / 规格",
    render: (row) => (
      <div className="customs-demo__cell">
        <strong>{row.item}</strong>
        <span>{row.specification}</span>
      </div>
    ),
  },
  { key: "quantity", header: "成交数量", align: "right", render: (row) => row.quantity },
  { key: "unit", header: "成交单位", render: (row) => row.unit },
  { key: "amount", header: "报关总价", align: "right", render: (row) => row.amount },
  { key: "currency", header: "币种", render: (row) => row.currency },
];

export function CustomsDemoDetail({ record }: { record: CustomsDemoRecord }) {
  return (
    <section className="customs-demo__detail" aria-label={`${record.declarationNo} 的两侧报关明细`}>
      <div className="customs-demo__detail-heading">
        <strong>两侧报关明细</strong>
        <span>
          来源 {record.sourceVersion} · 海关回传 {record.receiptVersion}
        </span>
      </div>
      <DataTable
        label="来源与海关回传明细"
        rows={record.lines}
        columns={columns}
        rowKey={(row) => row.id}
        minWidth={720}
        density="compact"
        rowTone={(row) => (row.isReceipt ? "accent" : undefined)}
      />
      <div className="customs-demo__conclusion">
        <Badge tone={record.tone}>{record.statusLabel}</Badge>
        <span>{record.difference}</span>
      </div>
      <p className="customs-demo__muted">回传文件：{record.sourceFile} · 以上金额仅为报关金额。</p>
    </section>
  );
}

export function CustomsDemoReview({ record, onClose }: { record: CustomsDemoRecord; onClose: () => void }) {
  return (
    <Dialog title="海关审核 · 示例" onClose={onClose} placement="right" className="customs-demo-review">
      <div className="customs-demo__dialog-body">
        <Alert tone="info" title="仅展示审核依据，不执行审核">
          {record.reviewNote}
        </Alert>
        <dl className="customs-demo__facts">
          <div>
            <dt>报关单号</dt>
            <dd>{record.declarationNo}</dd>
          </div>
          <div>
            <dt>申报抬头</dt>
            <dd>{record.company}</dd>
          </div>
          <div>
            <dt>来源版本</dt>
            <dd>{record.sourceVersion}</dd>
          </div>
          <div>
            <dt>海关回传版本</dt>
            <dd>{record.receiptVersion}</dd>
          </div>
          <div>
            <dt>预置审核状态</dt>
            <dd>{record.approvalLabel}</dd>
          </div>
        </dl>
        <CustomsDemoDetail record={record} />
        <Alert tone="warning" title="审核接口尚未接入">
          正式审核需由服务端核实当前两侧报关版本。海关审核不表示已开票或已回写 NS。
        </Alert>
        <div className="customs-demo__actions">
          <Button variant="primary" disabled>
            提交海关审核（未接入）
          </Button>
          <Button onClick={onClose}>返回列表</Button>
        </div>
      </div>
    </Dialog>
  );
}
