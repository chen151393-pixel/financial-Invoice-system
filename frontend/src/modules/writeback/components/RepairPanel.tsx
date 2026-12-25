import { useState } from "react";
import { Button, Card, CardContent, CardHeader, Dialog } from "../../../shared/components/ui";
import type { TaskDetail } from "../types";

const SAFETY =
  "NS 会先核对发票记录、明细金额与账单写前累计，任一不符则不改动任何账单。" +
  "若结果不明，任务会停在“结果不明”，须在 NS 核实后标记，不会自动重试。";

/**
 * 账单补写（2026-11-10）：NS 已建发票记录、账单累计未全部更新时，只补写账单，不新建发票记录。
 * 能否补写由后端 repair.allowed/reason 决定；NS 端再核对发票记录明细与账单写前累计，不符时不改动。
 */
export function RepairAction({
  task,
  busy,
  writing = false,
  onRepair,
}: {
  task: TaskDetail;
  busy: boolean;
  writing?: boolean;
  onRepair: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const record = task.request?.nsRecordId;
  if (task.state !== "partial" || !record) return null;
  const allowed = Boolean(task.actions.repair);
  return (
    <>
      <Button variant="primary" disabled={busy || writing || !allowed} onClick={() => setAsking(true)}>
        {writing ? "正在补写…" : "补写账单"}
      </Button>
      {asking && (
        <Dialog title="确认补写 NS 账单" busy={busy || writing} onClose={() => setAsking(false)}>
          <p>{`将把发票记录 ${record} 写入其明细中的账单：未更新的账单补写已开票金额与关联发票，已补齐的账单跳过。`}</p>
          <p className="wb-secondary">{SAFETY}</p>
          <div className="wb-dialog-actions">
            <Button disabled={busy || writing} onClick={() => setAsking(false)}>
              取消
            </Button>
            <Button
              variant="primary"
              disabled={busy || writing}
              onClick={() => {
                if (busy || writing) return;
                setAsking(false);
                onRepair();
              }}
            >
              确认补写
            </Button>
          </div>
        </Dialog>
      )}
    </>
  );
}

/** 部分写入时的处理步骤，与上方“补写账单”“已在 NS 手工补齐”两个操作对应。 */
export function RepairGuide({ task }: { task: TaskDetail }) {
  const record = task.request?.nsRecordId;
  if (task.state !== "partial" || !record) return null;
  return (
    <Card>
      <CardHeader title="怎么处理" description={`发票记录 ${record} 已在 NS 建成`} />
      <CardContent>
        <ol className="wb-guide">
          <li>先请 NS 管理员解决写入失败的原因，例如为回写角色开通“账单”编辑权限。</li>
          <li>点“补写账单”。只补没更新的账单，不会再建发票记录。</li>
          <li>如果已在 NS 手工改好，点“已在 NS 手工补齐”，填写依据后标记完成。</li>
        </ol>
        {!task.actions.repair && (
          <p className="wb-secondary">暂不能补写：{task.repair?.reason || "请刷新任务状态"}</p>
        )}
      </CardContent>
    </Card>
  );
}
