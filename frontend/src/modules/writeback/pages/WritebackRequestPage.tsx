import {
  Button,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  ErrorState,
  Skeleton,
} from "../../../shared/components/ui";
import { confirmPlan, confirmPreview, executeWrite, refreshTask, repairBills, resolveWrite } from "../api";
import { AllocationDetails } from "../components/AllocationDetails";
import { AuditLog } from "../components/AuditLog";
import { BillUsage } from "../components/BillUsage";
import { CandidateBills } from "../components/CandidateBills";
import { PlanForm } from "../components/PlanForm";
import { RepairGuide } from "../components/RepairPanel";
import { ResolveForm } from "../components/ResolveForm";
import { StatusCard } from "../components/StatusCard";
import { WriteChecks } from "../components/WriteChecks";
import type { ConfirmBody, ResolveBody, TaskDetail } from "../types";
import { useWritebackRequest } from "../hooks/useWritebackRequest";
import "../writeback.css";

export function TaskContent({
  task,
  busy,
  error,
  writing = false,
  unverified = false,
  onReload,
  onRefresh,
  onConfirm,
  onConfirmPreview,
  onExecute,
  onResolve,
  onRepair = () => {},
  canMatch = true,
}: {
  task: TaskDetail;
  busy: boolean;
  /** 最近一次操作的后端错误，显示在当前表单内。 */
  error?: string;
  writing?: boolean;
  unverified?: boolean;
  onReload?: () => void;
  onRefresh: () => void;
  onConfirm: (body: ConfirmBody) => void;
  onConfirmPreview: () => void;
  onExecute: () => void;
  onResolve: (body: ResolveBody) => void;
  onRepair?: () => void;
  canMatch?: boolean;
}) {
  const registrations = task.candidates?.registrationCheck?.records ?? [];
  const assigning = task.actions.confirm;
  // 电商分配表已列出账单三项金额；其他尚未生成方案的状态单独展示查询结果。
  const showCandidates = !task.plan && !(assigning && task.businessLine === "ecommerce");
  return (
    <>
      <StatusCard
        key={`status-${task.id}-${task.revision}`}
        task={task}
        busy={busy}
        writing={writing}
        unverified={unverified}
        canMatch={canMatch}
        error={error}
        onReload={onReload}
        onRefresh={onRefresh}
        onConfirmPreview={onConfirmPreview}
        onExecute={onExecute}
        onRepair={onRepair}
        onResolve={onResolve}
      />
      {registrations.length > 0 && (
        <Card>
          <CardHeader
            title="NS 已有同号发票登记"
            description="已拦截重复回写，请核对以下已有登记。此状态不代表本系统本次执行了写入。"
          />
          <CardContent flush>
            <DataTable
              label="已有发票登记"
              rows={registrations}
              rowKey={(row) => row.id}
              minWidth={480}
              columns={[
                { key: "id", header: "NS 记录 ID", render: (row) => row.id },
                { key: "number", header: "发票号码", render: (row) => row.number },
                { key: "date", header: "开票日期", render: (row) => row.date || "未提供" },
              ]}
            />
          </CardContent>
        </Card>
      )}
      {/* 部分写入从状态卡打开弹窗核实；结果不明时核实就是唯一的下一步，直接展开。 */}
      {task.actions.resolve && task.state !== "partial" && (
        <Card key={`resolve-${task.revision}`}>
          <CardHeader title="核实 NS 写入结果" />
          <CardContent>
            <ResolveForm task={task} busy={busy} error={error} onResolve={onResolve} />
          </CardContent>
        </Card>
      )}
      {assigning && (
        <PlanForm
          key={task.id + "-" + task.revision}
          task={task}
          busy={busy}
          error={error}
          onConfirm={onConfirm}
        />
      )}
      <div className="wb-columns">
        <div className="wb-columns__main">
          <BillUsage task={task} />
          {showCandidates && (
            <Card>
              <CardHeader
                title="NS 账单查询结果"
                description={
                  task.candidates
                    ? "剩余开票金额仅为查询结果，尚未预留。"
                    : task.businessLine === "ecommerce"
                      ? "按马帮自定义单号查询 NS 母采购单。唯一可用账单自动匹配，其他账单由采购人员按原 PO 分配。"
                      : "先查询账单，再确认归属和金额。"
                }
              />
              <CardContent flush>
                <CandidateBills task={task} />
              </CardContent>
            </Card>
          )}
          <AllocationDetails task={task} />
        </div>
        <aside className="wb-columns__side">
          <RepairGuide task={task} />
          <WriteChecks checks={task.checks} />
          <AuditLog audit={task.audit} />
        </aside>
      </div>
    </>
  );
}

export function WritebackRequestPage({
  requestId,
  canMatch = true,
}: {
  requestId: string;
  canMatch?: boolean;
}) {
  const { task, error, busy, writing, unverified, run, refresh } = useWritebackRequest(requestId);
  const current = task?.id === requestId ? task : null;
  // 有表单的状态把错误显示在表单内，避免同一错误出现两次。
  // 部分写入的核实表单在弹窗内，补写失败等错误仍须显示在页面上。
  const inForm = Boolean(
    current && (current.actions.confirm || (current.actions.resolve && current.state !== "partial")),
  );
  return (
    <div className="wb-prepare wb-detail">
      {error && !inForm && (
        <ErrorState
          title="操作未完成"
          message={error}
          action={
            <Button disabled={busy} onClick={refresh}>
              重新加载
            </Button>
          }
        />
      )}
      {current ? (
        <TaskContent
          task={current}
          busy={busy || unverified}
          canMatch={canMatch}
          error={error || undefined}
          writing={writing}
          unverified={unverified}
          onReload={refresh}
          onRefresh={() => void run(() => refreshTask(requestId, current.revision))}
          onConfirm={(body) => void run(() => confirmPlan(requestId, body))}
          onConfirmPreview={() => void run(() => confirmPreview(requestId, current.revision))}
          onExecute={() => void run(() => executeWrite(requestId, current.revision), true)}
          onResolve={(body) => void run(() => resolveWrite(requestId, body))}
          onRepair={() => void run(() => repairBills(requestId, current.revision), true)}
        />
      ) : (
        !error && <Skeleton label="正在加载回写任务" />
      )}
    </div>
  );
}
