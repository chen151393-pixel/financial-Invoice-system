import { useId, useState } from "react";
import { Badge, Button, Dialog, Field } from "../../shared/components/ui";
import { ownerOptions, statusLabels, type PreviewTask } from "./preview-tasks";

export function TaskPreviewDialog({
  task,
  onClose,
  onSave,
}: {
  task: PreviewTask;
  onClose: () => void;
  onSave: (taskId: string, owner: string) => void;
}) {
  const formId = useId();
  const [owner, setOwner] = useState(task.owner);
  const status = statusLabels[task.status];

  return (
    <Dialog title="维护演示分工" className="kit-dialog" onClose={onClose}>
      <form
        id={formId}
        onSubmit={(event) => {
          event.preventDefault();
          if (owner !== task.owner) onSave(task.id, owner);
        }}
      >
        <dl className="kit-dialog__facts">
          <div>
            <dt>供应商</dt>
            <dd>{task.supplier}</dd>
          </div>
          <div>
            <dt>开票任务</dt>
            <dd>{task.id}</dd>
          </div>
          <div>
            <dt>当前状态</dt>
            <dd>
              <Badge tone={status.tone}>{status.label}</Badge>
            </dd>
          </div>
          <div>
            <dt>业务端</dt>
            <dd>{task.line}</dd>
          </div>
          <div>
            <dt>应开金额</dt>
            <dd>{task.amount}</dd>
          </div>
        </dl>
        <Field label="采购负责人" grow>
          <select value={owner} onChange={(event) => setOwner(event.target.value)}>
            {ownerOptions.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </Field>
        <div className="kit-dialog__footer">
          <Button onClick={onClose}>取消</Button>
          <Button form={formId} type="submit" variant="primary" disabled={owner === task.owner}>
            保存演示分工
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
