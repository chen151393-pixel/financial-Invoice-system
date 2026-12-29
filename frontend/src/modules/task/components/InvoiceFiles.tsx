import type { ReactNode } from "react";
import { Badge, DataTable, EmptyState, Icon } from "../../../shared/components/ui";
import type { TaskInvoiceFile, TaskInvoiceFiles } from "../types/invoice-file";
import { formatTime } from "./format";
import { InvoiceFilePreview } from "./InvoiceFilePreview";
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
        <span className="it-help">
          {data?.pendingCount ? `尚缺 ${data.pendingCount} 份进项发票文件，` : ""}展开按子采购单查看
        </span>
        <span className="it-materials__chevron">
          <Icon name="chevronRight" />
        </span>
      </summary>
      <div className="it-materials__section">
        <div className="it-materials__heading">
          {uploadAction}
          <span className="it-help">
            {data?.upload.allowed
              ? "按已通过的比对结果关联子采购单，上传文件名需包含发票号码。"
              : data?.upload.reason || "请刷新详情获取发票文件状态。"}
          </span>
        </div>
        {data?.orders?.length ? (
          <DataTable
            label="进项发票文件清单"
            rows={data.orders}
            rowKey={(order) => `${order.orderId}:${order.recordNumber}`}
            minWidth={560}
            density="compact"
            columns={[
              {
                key: "order",
                header: "子采购单 / 报关单",
                render: (order) => (
                  <div className="it-materials__file">
                    <strong>{order.orderNumber || "子采购单号待获取"}</strong>
                    <span>{order.recordNumber}</span>
                  </div>
                ),
              },
              {
                key: "invoices",
                header: "对应进项发票 / 上传状态 / 归档信息",
                render: (order) =>
                  order.invoices.length ? (
                    <div className="it-materials__section">
                      {order.invoices.map((invoice) => (
                        <InvoiceFileEntry key={invoice.invoiceId} invoice={invoice} />
                      ))}
                    </div>
                  ) : (
                    <span className="it-help">尚未关联已通过比对的进项发票</span>
                  ),
              },
            ]}
          />
        ) : (
          <EmptyState
            title={data?.orders ? "暂无子采购单" : "发票文件状态待获取"}
            description={data?.orders ? "此任务没有子采购订单。" : "请刷新任务详情后重试。"}
          />
        )}
      </div>
    </details>
  );
}

function InvoiceFileEntry({ invoice }: { invoice: TaskInvoiceFile }) {
  return (
    <div className="it-materials__file">
      <div className="it-materials__heading">
        <strong>{invoice.invoiceNumber}</strong>
        <Badge tone={invoice.uploaded ? "success" : "warning"}>
          {invoice.uploaded ? "已上传" : "尚未上传"}
        </Badge>
        <InvoiceFilePreview invoice={invoice} />
      </div>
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
  );
}
