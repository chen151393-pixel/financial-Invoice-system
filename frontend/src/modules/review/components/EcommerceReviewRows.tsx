import { useState } from "react";
import type { Column } from "../../../shared/components/ui";
import { Alert, Badge, Button, DataTable, Dialog, EmptyState } from "../../../shared/components/ui";
import type {
  ContractButton,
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

export function EcommerceReviewRows({
  detail,
  contractButton: ContractPreview,
}: {
  detail: EcommerceReviewDetail;
  contractButton?: ContractButton;
}) {
  const [selected, setSelected] = useState<EcommercePurchaseGroup | null>(null);
  const source: Column<Row> = {
    key: "source",
    header: "报关项 / 明细来源",
    render: (row) =>
      row.kind === "declaration" ? (
        <span className="fr-tree">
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
  const contract: Column<Row> = {
    key: "contract",
    header: "子采购合同",
    render: (row) => {
      if (row.kind === "declaration" || !row.linked) return "—";
      const ref = row.line.contract;
      if (!ref) return <small>暂无可核实合同</small>;
      return (
        <>
          <span>{ref.filename}</span>
          {ref.lineNos.length > 1 && (
            <small>
              报关项 {ref.lineNos.join("、")} 共用，量价列于第 {ref.lineNos[0]} 项
            </small>
          )}
          {ContractPreview && <ContractPreview taskId={ref.taskId} orderId={ref.orderId} />}
        </>
      );
    },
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
          columns={[source, ...detailColumns, contract]}
          rows={rows}
          rowKey={(row) => row.key}
          rowTone={(row) => (row.kind === "purchase" ? "accent" : undefined)}
          density="compact"
          minWidth={1200}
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
