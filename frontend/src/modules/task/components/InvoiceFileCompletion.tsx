import { Badge, Button } from "../../../shared/components/ui";
import type { TaskInvoiceFiles } from "../types/invoice-file";
import "./task-materials.css";

/** 只展示后端返回的已关联发票文件归档状态，不在前端推断任务完结条件。 */
export function InvoiceFileCompletion({
  data,
  onView,
}: {
  data?: TaskInvoiceFiles | null;
  onView: () => void;
}) {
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
      <p className="it-help">{data?.summary || "请刷新任务详情后重试。"}</p>
      <div>
        <Button size="sm" onClick={onView}>
          查看进项发票文件
        </Button>
      </div>
    </section>
  );
}
