import type { ReactNode } from "react";
import { Badge, DataTable, EmptyState, Icon } from "../../../shared/components/ui";
import type { TaskInvoiceFiles } from "../types/invoice-file";
import { formatTime } from "./format";
import "./task-materials.css";

/** 与回签合同共用折叠样式；状态与可上传条件均由后端返回。 */
export function InvoiceFiles({
  data,
  uploadAction,
}: {
  data?: TaskInvoiceFiles | null;
  uploadAction?: ReactNode;
}) {
  return (
    <details className="it-materials it-materials__attachments">
      <summary>
        <strong>进项发票文件</strong>
        <Badge tone={!data?.items.length ? "neutral" : data.pendingCount ? "warning" : "success"}>
          {data?.summary || "归档状态待获取"}
        </Badge>
        <span className="it-help">展开查看关联发票</span>
        <span className="it-materials__chevron">
          <Icon name="chevronRight" />
        </span>
      </summary>
      <div className="it-materials__section">
        <div className="it-materials__heading">
          {uploadAction}
          <span className="it-help">
            {data?.upload.allowed
              ? "上传供应商开具的进项发票 PDF 或图片，按发票号码归档。"
              : data?.upload.reason || "请刷新详情获取发票文件状态。"}
          </span>
        </div>
        {data?.items.length ? (
          <DataTable
            label="进项发票文件清单"
            rows={data.items}
            rowKey={(invoice) => `${invoice.invoiceId}:${invoice.recordNumber}`}
            minWidth={640}
            density="compact"
            columns={[
              {
                key: "invoice",
                header: "关联发票 / 报关单",
                render: (invoice) => (
                  <div className="it-materials__file">
                    <strong>{invoice.invoiceNumber}</strong>
                    <span>{invoice.recordNumber}</span>
                    <span>子采购单：{invoice.orderNumbers.join("、") || "单号待获取"}</span>
                  </div>
                ),
              },
              {
                key: "status",
                header: "上传状态",
                render: (invoice) => (
                  <Badge tone={invoice.uploaded ? "success" : "warning"}>
                    {invoice.uploaded ? "已上传" : "尚未上传"}
                  </Badge>
                ),
              },
              {
                key: "file",
                header: "文件与归档信息",
                render: (invoice) => (
                  <div className="it-materials__file">
                    <span>{invoice.filename || "尚无进项发票文件"}</span>
                    {invoice.uploadedAt && (
                      <span>
                        {invoice.uploadedBy} · {formatTime(invoice.uploadedAt)}
                      </span>
                    )}
                    {invoice.archivePath && (
                      <details>
                        <summary>归档位置</summary>
                        <p>{invoice.archivePath}</p>
                      </details>
                    )}
                  </div>
                ),
              },
            ]}
          />
        ) : (
          <EmptyState
            title={data ? "暂无已通过比对的进项发票" : "发票文件状态待获取"}
            description={data ? "完成发票比对后，可在此查看关联发票并上传原文件。" : "请刷新任务详情后重试。"}
          />
        )}
      </div>
    </details>
  );
}
