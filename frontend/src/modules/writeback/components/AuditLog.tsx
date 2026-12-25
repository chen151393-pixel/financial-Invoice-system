import { Card, CardContent, CardHeader } from "../../../shared/components/ui";
import { dateTime } from "../../../shared/format/time";
import type { TaskDetail } from "../types";

const actionLabels: Record<string, string> = {
  queued: "生成任务",
  invalidated: "审核失效",
  queried: "查询完成",
  query_failed: "查询失败",
  plan_confirmed: "确认方案",
  preview_confirmed: "确认写入金额",
  write_started: "开始写入 NS",
  write_finished: "写入结束",
  write_resolved: "人工核实写入结果",
  repair_started: "开始补写账单",
  repair_finished: "补写账单结束",
  changed_after_write: "写入后审核变化",
};

export function AuditLog({ audit }: { audit: TaskDetail["audit"] }) {
  return (
    <Card>
      <CardHeader title="处理记录" />
      <CardContent>
        <ol className="wb-audit">
          {audit.map((item, index) => {
            const detail = item.detail.reason || item.detail.evidence;
            return (
              <li key={`${item.at}-${index}`}>
                <strong>{actionLabels[item.action] || "任务处理"}</strong> · {item.actorName || item.actor}
                <span className="wb-secondary">{dateTime(item.at)}</span>
                {detail && <span className="wb-secondary">{detail}</span>}
              </li>
            );
          })}
        </ol>
      </CardContent>
    </Card>
  );
}
