import { useState } from "react";
import { Link } from "react-router";
import { matchingInvoicePath } from "../../../app/paths";
import { Button, Card, Dialog, Icon, Stepper } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import { dateTime } from "../../../shared/format/time";
import { statusCopy } from "../status-copy";
import type { ResolveBody, TaskDetail } from "../types";
import { RepairAction } from "./RepairPanel";
import { ResolveForm } from "./ResolveForm";

interface Props {
  task: TaskDetail;
  busy: boolean;
  writing: boolean;
  unverified: boolean;
  canMatch: boolean;
  error?: string;
  onReload?: () => void;
  onRefresh: () => void;
  onConfirmPreview: () => void;
  onExecute: () => void;
  onRepair: () => void;
  onResolve: (body: ResolveBody) => void;
}

// 没有其他可执行操作的状态，重新查询就是当前的下一步。
const REFRESH_FIRST = ["queued", "waiting_bill", "blocked"];

// 发票身份、当前状态、主操作与进度。能否操作以后端 actions 为准，点击后后端仍会重新校验。
export function StatusCard({
  task,
  busy,
  writing,
  unverified,
  canMatch,
  error,
  onReload,
  onRefresh,
  onConfirmPreview,
  onExecute,
  onRepair,
  onResolve,
}: Props) {
  const [checked, setChecked] = useState(false);
  const [dialog, setDialog] = useState<"execute" | "resolve" | null>(null);
  const copy = statusCopy(task, writing, unverified);
  const { actions, request } = task;
  const executing = writing || task.state === "executing" || request?.state === "executing";
  const repairing = task.state === "partial";
  const invoiceDate = request?.invoice.date || task.invoice?.invoice_date?.slice(0, 10);
  return (
    <Card className="wb-status">
      <div className="wb-status__invoice">
        <div>
          <h2>发票 {task.invoiceNo}</h2>
          <p>
            {task.vendorName}
            {invoiceDate && ` · 开票日期 ${invoiceDate}`} · 含税 <strong>{money(task.amount)} 元</strong>
            {task.historical && " · 历史发票，须人工核实"}
          </p>
        </div>
        <div className="wb-status__links">
          {canMatch && <Link to={matchingInvoicePath(task.invoiceId)}>查看匹配审核</Link>}
          {onReload && (
            <Button variant="ghost" size="sm" disabled={busy && !unverified} onClick={onReload}>
              刷新任务状态
            </Button>
          )}
        </div>
      </div>
      <div className="wb-status__main">
        <div className="wb-status__message" role="status">
          <span className="wb-status__icon" data-tone={copy.tone}>
            <Icon name={copy.icon} />
          </span>
          <div>
            <strong>{copy.title}</strong>
            <p>{copy.text}</p>
          </div>
        </div>
        <div className="wb-status__actions">
          {(actions.refresh || task.querying) && (
            <Button
              variant={REFRESH_FIRST.includes(task.state) ? "primary" : "secondary"}
              disabled={busy || !actions.refresh}
              onClick={onRefresh}
            >
              {task.querying ? "正在查询" : "重新查询账单"}
            </Button>
          )}
          {repairing && actions.resolve && (
            <Button disabled={busy || writing} onClick={() => setDialog("resolve")}>
              已在 NS 手工补齐
            </Button>
          )}
          <RepairAction task={task} busy={busy} writing={writing} onRepair={onRepair} />
          {!repairing && (actions.execute || executing) && (
            <Button
              variant="primary"
              disabled={busy || executing || unverified}
              aria-busy={executing}
              onClick={() => setDialog("execute")}
            >
              {executing ? "正在回写…" : unverified ? "回写结果待核实" : "回写到 NS"}
            </Button>
          )}
        </div>
      </div>
      {actions.confirmPreview && (
        <div className="wb-status__confirm">
          <label className="wb-check">
            <input
              type="checkbox"
              checked={checked}
              disabled={busy}
              onChange={(event) => setChecked(event.target.checked)}
            />
            已核对下方每张账单的本次开票金额，以及写入前后的已开票和剩余开票金额
          </label>
          <Button variant="primary" disabled={busy || !checked} onClick={onConfirmPreview}>
            确认金额
          </Button>
        </div>
      )}
      {request?.confirmedBy && (
        <p className="wb-status__note">
          {request.confirmedByName || request.confirmedBy} 于 {dateTime(request.confirmedAt)} 确认金额
        </p>
      )}
      <div className="wb-status__steps">
        <Stepper label="回写进度" steps={task.steps} />
      </div>
      {dialog === "execute" && (
        <Dialog title="确认回写到 NS" busy={busy || executing} onClose={() => setDialog(null)}>
          <p>将在 NS 做以下修改：</p>
          <ul className="wb-dialog-list">
            <li>新建发票 {task.invoiceNo} 的登记记录</li>
            {task.billUsage.map((bill) => (
              <li key={bill.billId}>
                账单 {bill.billNumber} 已开票金额由 {money(bill.before.billed)} 改为{" "}
                <strong>{money(bill.after.billed)} 元</strong>
              </li>
            ))}
          </ul>
          <p className="wb-secondary">
            写入后本系统不能撤回，更正须由财务在 NS 处理。若结果不明，须在 NS 核实后标记，不会自动重发。
          </p>
          <div className="wb-dialog-actions">
            <Button disabled={busy || executing} onClick={() => setDialog(null)}>
              取消
            </Button>
            <Button
              variant="primary"
              disabled={busy || executing}
              onClick={() => {
                if (busy || executing) return;
                setDialog(null);
                onExecute();
              }}
            >
              确认回写
            </Button>
          </div>
        </Dialog>
      )}
      {dialog === "resolve" && (
        <Dialog title="核实 NS 写入结果" busy={busy} onClose={() => setDialog(null)}>
          <ResolveForm task={task} busy={busy} error={error} onResolve={onResolve} />
        </Dialog>
      )}
    </Card>
  );
}
