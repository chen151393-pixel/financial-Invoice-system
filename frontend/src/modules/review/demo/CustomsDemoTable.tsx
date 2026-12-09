import { Badge, Button, DataTable, EmptyState, type Column } from "../../../shared/components/ui";
import { CustomsDemoDetail } from "./CustomsDemoDetail";
import type { CustomsDemoRecord } from "./customs-demo-types";

export function CustomsDemoTable({
  rows,
  expanded,
  onExpand,
  onReview,
  onReset,
}: {
  rows: readonly CustomsDemoRecord[];
  expanded: readonly string[];
  onExpand: (id: string) => void;
  onReview: (record: CustomsDemoRecord) => void;
  onReset: () => void;
}) {
  if (!rows.length)
    return (
      <EmptyState
        title="没有符合条件的报关样例"
        description="可调整抬头、关键词或比对状态。"
        action={<Button onClick={onReset}>清空筛选</Button>}
      />
    );
  const columns: readonly Column<CustomsDemoRecord>[] = [
    {
      key: "number",
      header: "报关单号 / 来源单号",
      width: "25%",
      render: (row) => (
        <div className="customs-demo__cell">
          <Button
            variant="ghost"
            size="sm"
            aria-expanded={expanded.includes(row.id)}
            aria-label={`${expanded.includes(row.id) ? "收起" : "展开"}${row.declarationNo}明细`}
            onClick={() => onExpand(row.id)}
          >
            {row.declarationNo}
          </Button>
          <span>{row.sourceNo}</span>
        </div>
      ),
    },
    {
      key: "company",
      header: "申报抬头 / 出口日期",
      width: "21%",
      render: (row) => (
        <div className="customs-demo__cell">
          <strong>{row.company}</strong>
          <span>{row.exportDate}</span>
        </div>
      ),
    },
    { key: "count", header: "商品项", width: "8%", render: (row) => row.itemCount },
    {
      key: "match",
      header: "比对结果",
      width: "18%",
      render: (row) => (
        <div className="customs-demo__cell">
          <Badge tone={row.tone}>{row.statusLabel}</Badge>
          <span>{row.difference}</span>
        </div>
      ),
    },
    {
      key: "approval",
      header: "海关审核",
      width: "12%",
      render: (row) => <Badge tone={row.approved ? "success" : "neutral"}>{row.approvalLabel}</Badge>,
    },
    {
      key: "action",
      header: "操作",
      render: (row) => (
        <Button variant="ghost" size="sm" onClick={() => onReview(row)}>
          查看审核示例
        </Button>
      ),
    },
  ];
  return (
    <DataTable
      label="报关比对样例列表"
      rows={rows}
      columns={columns}
      rowKey={(row) => row.id}
      minWidth={1080}
      density="compact"
      renderDetails={(row) => (expanded.includes(row.id) ? <CustomsDemoDetail record={row} /> : null)}
    />
  );
}
