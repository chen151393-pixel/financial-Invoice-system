import type { ReactNode } from "react";
import { Badge, Button } from "../../../shared/components/ui";
import type { TaskInvoiceFiles } from "../types/invoice-file";
import "./task-materials.css";

/** 完成节点与侧栏共用归档状态，侧栏额外提供上传入口。 */
export function InvoiceFileCompletion({
  data,
  onView,
  uploadAction,
}: {
  data?: TaskInvoiceFiles | null;
  onView: () => void;
  uploadAction?: ReactNode;
}) {
  const reason = uploadAction && data && !data.upload.allowed ? data.upload.reason : "";
  const summary = data?.summary || "请刷新任务详情后重试。";
  return (
    <section className="it-materials__section" aria-label="进项发票文件完结状态">
      <div className="it-materials__heading">
        <h4>进项发票文件</h4>
        <Badge
          tone={!data?.archiveStatus ? "neutral" : data.archiveStatus === "ready" ? "success" : "warning"}
        >
          {data?.archiveStatusLabel || "归档状态待获取"}
        </Badge>
      </div>
      <p className="it-help">
        {reason.startsWith(summary) ? reason : [summary, reason].filter(Boolean).join(" · ")}
      </p>
      <div className="it-materials__heading">
        <Button size="sm" onClick={onView}>
          查看进项发票文件
        </Button>
        {uploadAction}
      </div>
    </section>
  );
}
