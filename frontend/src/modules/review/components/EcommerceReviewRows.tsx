import type { Column } from "../../../shared/components/ui";
import { Alert, Badge, DataTable, EmptyState } from "../../../shared/components/ui";
import type {
  EcommerceDeclarationLine,
  EcommercePurchaseLine,
  EcommerceReviewDetail,
} from "../ecommerce-review-api";
import "./review-levels.css";

type Row =
  | { kind: "declaration"; line: EcommerceDeclarationLine; key: string }
  | { kind: "purchase"; line: EcommercePurchaseLine; key: string; linked: boolean };

const columns: Column<Row>[] = [
  {
    key: "source",
    header: "报关项 / 明细来源",
    render: (row) =>
      row.kind === "declaration" ? (
        <span className="fr-tree">
          <strong>报关项 {row.line.lineNo}</strong>
          {!row.line.purchases.length && <small>暂无关联采购行</small>}
        </span>
      ) : row.linked ? (
        <span className="fr-tree fr-tree--purchase">子采购行</span>
      ) : (
        <Badge tone="warning">待核实关联</Badge>
      ),
  },
  {
    key: "order",
    header: "子采购单号",
    render: (row) =>
      row.kind === "purchase" ? (
        <>
          <span className="fr-order-no">{row.line.orderNo}</span>
          {row.line.packingLineId && <small>箱单行 {row.line.packingLineId}</small>}
        </>
      ) : (
        "—"
      ),
  },
  {
    key: "supplier",
    header: "供应商",
    render: (row) => (row.kind === "purchase" ? row.line.supplier || "—" : "—"),
  },
  { key: "code", header: "商品编码 / SKU", render: ({ line }) => line.itemCode || "—" },
  { key: "name", header: "品名", render: ({ line }) => line.name || "—" },
  { key: "model", header: "规格型号", render: ({ line }) => line.model || "—" },
  { key: "quantity", header: "数量", align: "right", render: ({ line }) => line.quantity ?? "—" },
  { key: "unit", header: "单位", render: ({ line }) => line.unit || "—" },
  { key: "price", header: "单价", align: "right", render: ({ line }) => line.unitPrice ?? "—" },
  {
    key: "amount",
    header: "金额",
    align: "right",
    render: ({ line }) =>
      line.amount === null ? "—" : [line.currency, line.amount].filter(Boolean).join(" "),
  },
];

export function EcommerceReviewRows({ detail }: { detail: EcommerceReviewDetail }) {
  const rows: Row[] = detail.lines.flatMap((line): Row[] => [
    { kind: "declaration", line, key: `declaration-${line.id}` },
    ...line.purchases.map(
      (purchase): Row => ({
        kind: "purchase",
        linked: true,
        line: purchase,
        key: `purchase-${purchase.id}`,
      }),
    ),
  ]);
  for (const line of detail.unlinked) {
    rows.push({ kind: "purchase", linked: false, line, key: `purchase-${line.id}` });
  }
  return (
    <div className="fr-comparison-lines">
      {detail.notice && (
        <Alert title="采购行关联待核实" tone="warning">
          {detail.notice}
        </Alert>
      )}
      {rows.length ? (
        <DataTable
          label="电商报关行与子采购行"
          columns={columns}
          rows={rows}
          rowKey={(row) => row.key}
          rowTone={(row) => (row.kind === "purchase" ? "accent" : undefined)}
          density="compact"
          minWidth={1050}
        />
      ) : (
        <EmptyState title="暂无报关与采购明细" />
      )}
    </div>
  );
}
