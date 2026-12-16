import { useState } from "react";
import type { Column } from "../../../shared/components/ui";
import { Alert, Badge, Button, DataTable, Dialog, EmptyState } from "../../../shared/components/ui";
import type {
  EcommerceDeclarationLine,
  EcommercePurchaseGroup,
  EcommercePurchaseLine,
  EcommerceReviewDetail,
} from "../ecommerce-review-api";
import "./review-levels.css";
import "./purchase-dialog.css";

type Row =
  | { kind: "declaration"; line: EcommerceDeclarationLine; key: string }
  | { kind: "purchase"; line: EcommercePurchaseGroup; key: string; linked: true }
  | { kind: "purchase"; line: EcommercePurchaseLine; key: string; linked: false };

const detailColumns: Column<Row>[] = [
  {
    key: "order",
    header: "采购单号",
    width: "15%",
    render: (row) =>
      row.kind === "purchase" ? (
        <>
          <span>{row.line.purchaseOrderNos?.join("、") || "—"}</span>
          {row.line.packingLineId && (
            <small className="fr-packing-line" title={`箱单行 ${row.line.packingLineId}`}>
              箱单行 {row.line.packingLineId}
            </small>
          )}
        </>
      ) : (
        "—"
      ),
  },
  {
    key: "supplier",
    header: "供应商",
    width: "13%",
    render: (row) => (row.kind === "purchase" ? row.line.supplier || "—" : "—"),
  },
  {
    key: "sku",
    header: "SKU",
    width: "12%",
    render: (row) => (row.kind === "declaration" ? row.line.sku : row.line.itemCode) || "—",
  },
  { key: "name", header: "品名", width: "9%", render: ({ line }) => line.name || "—" },
  { key: "model", header: "规格型号", width: "8%", render: ({ line }) => line.model || "—" },
  {
    key: "quantity",
    header: "数量",
    width: "6%",
    align: "right",
    render: ({ line }) => line.quantity ?? "—",
  },
  { key: "unit", header: "单位", width: "4%", align: "center", render: ({ line }) => line.unit || "—" },
  { key: "price", header: "单价", width: "8%", align: "right", render: ({ line }) => line.unitPrice ?? "—" },
  {
    key: "amount",
    header: "金额",
    width: "11%",
    align: "right",
    render: (row) => {
      const { line } = row;
      const lineNos = row.kind === "purchase" && row.linked ? row.line.contract?.lineNos : undefined;
      return (
        <>
          <strong>{line.amount ?? "—"}</strong>
          {line.amount !== null && line.currency && <small>{line.currency}</small>}
          {lineNos && lineNos.length > 1 && (
            <small>
              报关项 {lineNos.join("、")} 共用，量价列于第 {lineNos[0]} 项
            </small>
          )}
        </>
      );
    },
  },
];

export function EcommerceReviewRows({ detail }: { detail: EcommerceReviewDetail }) {
  const [selected, setSelected] = useState<EcommercePurchaseGroup | null>(null);
  const source: Column<Row> = {
    key: "source",
    header: "报关项 / 明细来源",
    width: "14%",
    render: (row) =>
      row.kind === "declaration" ? (
        <span className="fr-tree fr-tree--customs">
          <strong>报关项 {row.line.lineNo}</strong>
          {!row.line.purchases.length && <small>暂无关联采购行</small>}
        </span>
      ) : row.linked ? (
        <span className="fr-tree fr-tree--purchase">
          {row.line.contract ? `合同行 ${row.line.contract.number}` : "子采购行"}
          {!!row.line.members?.length && (
            <Button
              size="sm"
              variant="ghost"
              aria-haspopup="dialog"
              aria-label={`查看${row.line.supplier}的${row.line.name}合并前 ${row.line.members.length} 行`}
              onClick={() => setSelected(row.line)}
            >
              合并 {row.line.members.length} 行
            </Button>
          )}
        </span>
      ) : (
        <Badge tone="warning">待核实关联</Badge>
      ),
  };
  const rows: Row[] = detail.lines.flatMap((line): Row[] => [
    { kind: "declaration", line, key: `declaration-${line.id}` },
    ...line.purchases.map(
      (purchase): Row => ({
        kind: "purchase",
        linked: true,
        line: purchase,
        key: `purchase-${line.id}-${purchase.id}`,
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
          label="电商报关行与子采购合同行"
          columns={[source, ...detailColumns]}
          rows={rows}
          rowKey={(row) => row.key}
          rowTone={(row) => (row.kind === "purchase" ? "accent" : undefined)}
          density="compact"
          minWidth={1100}
        />
      ) : (
        <EmptyState title="暂无报关与采购明细" />
      )}
      {selected && (
        <Dialog title="合并前采购明细" onClose={() => setSelected(null)} className="fr-purchase-dialog">
          <div className="fr-purchase-dialog__body">
            <p className="fr-purchase-dialog__hint">
              {selected.supplier} · {selected.name} · 合计 {selected.quantity ?? "—"} {selected.unit} ·{" "}
              {selected.currency} {selected.amount ?? "—"}
            </p>
            <DataTable
              label="原始子采购行"
              columns={detailColumns}
              rows={selected.members.map(
                (line): Row => ({ kind: "purchase", linked: false, line, key: line.id }),
              )}
              rowKey={(row) => row.key}
              density="compact"
              minWidth={960}
            />
          </div>
        </Dialog>
      )}
    </div>
  );
}
