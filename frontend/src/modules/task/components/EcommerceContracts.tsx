import { useEffect, useRef, useState } from "react";
import { Alert, Badge, Button, DataTable, Dialog, EmptyState } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import { downloadContracts, previewContract } from "../api/ecommerceContracts";
import type { ContractPreview, EcommerceContractRow, TaskDetail } from "../types/task";
import "./ecommerce-contracts.css";

function ContractLines({ rows }: { rows: EcommerceContractRow[] }) {
  const [expanded, setExpanded] = useState<string>();
  return (
    <DataTable
      label="电商子采购合同行"
      density="compact"
      minWidth={680}
      rows={rows}
      rowKey={(row) => row.id}
      columns={[
        { key: "name", header: "报关品名", render: (row) => row.name },
        { key: "unit", header: "单位", render: (row) => row.unit },
        { key: "quantity", header: "数量", align: "right", render: (row) => row.quantity },
        { key: "price", header: "含税单价", align: "right", render: (row) => row.unitPrice },
        { key: "amount", header: "含税金额（元）", align: "right", render: (row) => money(row.amount) },
        {
          key: "sources",
          header: "采购来源",
          align: "center",
          render: (row) =>
            row.sources?.length ? (
              <Button
                size="sm"
                variant="ghost"
                aria-expanded={expanded === row.id}
                onClick={() => setExpanded(expanded === row.id ? undefined : row.id)}
              >
                {expanded === row.id ? "收起来源" : `查看来源（${row.sources.length}）`}
              </Button>
            ) : (
              "—"
            ),
        },
      ]}
      renderDetails={(row) =>
        expanded === row.id && row.sources?.length ? (
          <DataTable
            label={`${row.name}的采购来源`}
            density="compact"
            rows={row.sources}
            rowKey={(source) => source.id}
            columns={[
              { key: "po", header: "原采购单号", render: (s) => s.purchaseOrderNo || "—" },
              { key: "sku", header: "SKU", render: (s) => s.sku || "—" },
              { key: "line", header: "报关项号", render: (s) => s.lineNo || "—" },
              { key: "packing", header: "箱单行", render: (s) => s.packingLineId },
              {
                key: "quantity",
                header: "分配数量",
                align: "right",
                render: (s) => `${s.quantity} ${s.unit}`,
              },
              { key: "price", header: "来源单价", align: "right", render: (s) => s.unitPrice },
              { key: "amount", header: "含税金额（元）", align: "right", render: (s) => money(s.amount) },
            ]}
          />
        ) : null
      }
    />
  );
}

type Preview = ContractPreview & { orderId: string };

const note = "合同单价显示两位小数，反乘数量可能有尾差。含税金额按采购来源汇总。";

function useContractFiles(detail: TaskDetail | string, disabled: boolean) {
  const [preview, setPreview] = useState<Preview>();
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function run(action: "preview" | "download", orderId?: string) {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setError("");
    setPending(`${action}-${orderId ?? "all"}`);
    try {
      if (action === "preview" && orderId) {
        const result = await previewContract(detail, orderId, controller.signal);
        if (!controller.signal.aborted) setPreview({ ...result, orderId });
      } else {
        await downloadContracts(detail, controller.signal, orderId, preview?.sha256);
      }
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(reason instanceof Error ? reason.message : "合同读取失败，请重试");
    } finally {
      if (!controller.signal.aborted) setPending("");
    }
  }

  const blocked = disabled || !!pending;
  const dialog = preview && (
    <Dialog
      title="合同预览"
      className="it-contract-dialog"
      busy={!!pending}
      onClose={() => {
        setPreview(undefined);
        setError("");
      }}
      actions={
        <Button
          variant="primary"
          size="sm"
          disabled={blocked}
          onClick={() => void run("download", preview.orderId)}
        >
          {pending ? "下载中…" : "下载 Excel"}
        </Button>
      }
    >
      <p className="it-help">
        {preview.filename} · {note}
      </p>
      {preview.hasStamp === false && <Alert tone="warning">需方尚未配置印章，下载的合同为无章版本。</Alert>}
      {error && <Alert tone="danger">{error}</Alert>}
      <div className="it-contract-sheet" role="region" aria-label="合同工作表，可横向滚动">
        <table aria-label="采购合同正文">
          <tbody>
            {preview.rows.map((cells, i) => (
              <tr key={i}>
                {cells.map((cell, j) => (
                  <td key={j} rowSpan={cell.rowSpan} colSpan={cell.colSpan}>
                    {cell.text}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Dialog>
  );
  return { pending, blocked, run, dialog, error: preview ? "" : error };
}

export function ReviewContractButton({ taskId, orderId }: { taskId: string; orderId: string }) {
  const { blocked, run, error, dialog } = useContractFiles(taskId, false);
  return (
    <>
      <Button
        size="sm"
        aria-haspopup="dialog"
        disabled={blocked}
        onClick={() => void run("preview", orderId)}
      >
        {blocked ? "处理中…" : "预览合同"}
      </Button>
      {error && <Alert tone="danger">{error}</Alert>}
      {dialog}
    </>
  );
}

export function EcommerceContracts({ detail, busy }: { detail: TaskDetail; busy: boolean }) {
  const { pending, blocked, run, error, dialog } = useContractFiles(
    detail,
    busy || !detail.contractAccess?.allowed,
  );
  // 同名合同也按子采购单 ID 分组，旧版接口缺少 ID 时按单号展示。
  const orders = new Map<string, EcommerceContractRow[]>();
  for (const row of detail.contractRows ?? []) {
    const key = row.orderId ? `id:${row.orderId}` : `number:${row.orderNumber}`;
    const rows = orders.get(key) ?? [];
    rows.push(row);
    orders.set(key, rows);
  }
  const missingOrderId = [...orders.values()].some(([row]) => !row.orderId);
  const unavailable = orders.size > 0 && (detail.contractAccess == null || missingOrderId);
  return (
    <section className="it-materials__section" aria-label="子采购合同">
      <div className="it-materials__heading">
        <h4>子采购合同</h4>
        <Badge tone="info">随通知生成</Badge>
        <span className="it-help">每张子采购单单独生成合同，不保存共享盘。</span>
        {orders.size > 1 && !unavailable && (
          <Button size="sm" disabled={blocked} onClick={() => void run("download")}>
            {pending === "download-all" ? "打包中…" : `全部下载 ZIP（${orders.size} 份）`}
          </Button>
        )}
      </div>
      {!orders.size ? (
        <EmptyState
          title="暂无可预览的合同行"
          description={detail.contractAccess?.reason || detail.sourceMessage}
        />
      ) : unavailable ? (
        <Alert tone="warning">当前服务未返回完整的合同资料。已显示合同行，预览与下载需要更新后端服务。</Alert>
      ) : !detail.contractAccess?.allowed ? (
        <Alert tone="warning">{detail.contractAccess?.reason || detail.sourceMessage}</Alert>
      ) : (
        <span className="it-help">{note}</span>
      )}
      {error && <Alert tone="danger">{error}</Alert>}
      {Array.from(orders, ([key, rows]) => {
        const id = rows[0].orderId;
        return (
          <div className="it-materials__section" key={key}>
            <div className="it-materials__heading">
              <strong title={rows[0].orderNumber}>{rows[0].filename || rows[0].orderNumber}</strong>
              <Button
                size="sm"
                disabled={!id || (blocked && pending !== `preview-${id}`)}
                aria-disabled={blocked || !id}
                onClick={() => {
                  if (!blocked && id) void run("preview", id);
                }}
              >
                {pending === `preview-${id}` ? "读取中…" : "预览合同"}
              </Button>
              <Button size="sm" disabled={blocked || !id} onClick={() => id && void run("download", id)}>
                {pending === `download-${id}` ? "下载中…" : "下载 Excel"}
              </Button>
            </div>
            <ContractLines rows={rows} />
          </div>
        );
      })}
      {dialog}
    </section>
  );
}
