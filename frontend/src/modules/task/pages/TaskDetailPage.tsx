import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import type { TaskUploadScope } from "../../../shared/api/task-upload-scope";
import { LiveRefreshNotice } from "../../../shared/components/ui";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { paths } from "../../../app/paths";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ErrorState,
  Skeleton,
} from "../../../shared/components/ui";
import {
  closeTaskLine,
  getTask,
  getSupplierTask,
  prepareDeclarationDocument,
  prepareTaskDocument,
  recordTaskNotification,
  saveTaskNotification,
  saveSupplierTaskNotification,
  recordSupplierTaskNotification,
} from "../api/task";
import { formatTime } from "../components/format";
import { SignedContractUpload } from "../components/SignedContractUpload";
import { SignedRevokeDialog } from "../components/SignedRevokeDialog";
import { TaskDocuments } from "../components/TaskDocuments";
import { InvoiceFiles } from "../components/InvoiceFiles";
import { InvoiceFileCompletion } from "../components/InvoiceFileCompletion";
import { TaskHistory } from "../components/TaskHistory";
import { TaskLines } from "../components/TaskLines";
import { TaskReceiptCard } from "../components/TaskReceiptCard";
import { TaskNotification } from "../components/TaskNotification";
import { TaskOverview, type Section } from "../components/TaskOverview";
import { TaskReview } from "../components/TaskReview";
import { useDelivery } from "../hooks/useDelivery";
import type {
  ClosureRequest,
  DeclarationDocumentType,
  NotificationDraft,
  NotificationRecord,
  SignedContract,
  TaskDetail,
} from "../types/task";
import "./task.css";
import "./task-detail.css";

const SECTIONS: readonly Section[] = [
  "review",
  "documents",
  "notification",
  "invoices",
  "comparison",
  "completion",
];

// 地址中的 #task-节点 优先（如从发票比对返回）；否则停在后端标记的当前节点
function hashSection(): Section | null {
  const key = window.location.hash.replace("#task-", "");
  return SECTIONS.find((item) => item === key) ?? null;
}
function currentSection(detail: TaskDetail): Section {
  return detail.steps.find((step) => step.state === "current")?.key ?? "completion";
}
type Remote = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: TaskDetail };
type Feedback = { error: boolean; text: string } | null;

/**
 * 开票任务详情：概览 + 六个节点；左侧「当前节点」卡片放该节点的处理内容（进入页面即停在当前节点），
 * 发票比对节点展示应开明细与收票进度；右侧为完结资料、流转记录和任务信息。
 */
export function TaskDetailPage({
  id,
  grouped = false,
  canMatch = false,
  renderInvoiceUpload,
}: {
  id: string;
  grouped?: boolean;
  canMatch?: boolean;
  renderInvoiceUpload?: (options: {
    disabled: boolean;
    onUploaded: () => void;
    label: string;
    taskScope: TaskUploadScope;
  }) => ReactNode;
}) {
  const [searchParams] = useSearchParams();
  const completed = searchParams.get("completed") === "1";
  const [state, setState] = useState<Remote>({ kind: "loading" });
  const [refresh, setRefresh] = useState(0);
  const [chosen, setChosen] = useState<Section | null>(hashSection);
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [uploading, setUploading] = useState(false);
  const [revoking, setRevoking] = useState<SignedContract | null>(null);
  const detail = state.kind === "ready" ? state.data : null;
  const current = detail ? currentSection(detail) : "documents";
  const section = chosen ?? current;
  const read = useCallback(
    (signal?: AbortSignal) => (grouped ? getSupplierTask(id, completed, signal) : getTask(id, signal)),
    [id, grouped, completed],
  );
  const deliveryChanged = useCallback(async () => {
    const data = await read();
    setState({ kind: "ready", data });
  }, [read]);
  const delivery = useDelivery(detail?.notificationTaskId || id, deliveryChanged, section === "notification");
  const live = useLiveQuery({
    queryKey: JSON.stringify([id, grouped, completed, refresh]),
    paused: busy !== null || uploading || revoking !== null,
    read: (signal) => read(signal),
    receive: (data) => setState({ kind: "ready", data }),
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "任务加载失败" }),
  });

  useEffect(() => {
    const sync = () => setChosen(hashSection());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  function navigate(next: Section) {
    setChosen(next);
    window.location.hash = `task-${next}`;
  }

  async function prepare(orderId: string) {
    if (busy) return;
    setBusy(orderId);
    setFeedback(null);
    try {
      const sourceId = detail?.documents.find((doc) => doc.orderId === orderId)?.taskId || id;
      const changed = await prepareTaskDocument(sourceId, orderId);
      const data = grouped ? await read() : changed;
      setState({ kind: "ready", data });
      setFeedback({ error: false, text: "子采购合同已保存到共享盘。" });
    } catch (error) {
      setFeedback({ error: true, text: error instanceof Error ? error.message : "获取原件失败，流程未推进" });
    } finally {
      setBusy(null);
    }
  }
  async function retryDeclaration(type: DeclarationDocumentType, sourceId = id) {
    if (busy) return;
    setBusy(`${sourceId}:${type}`);
    setFeedback(null);
    try {
      const changed = await prepareDeclarationDocument(sourceId, type);
      const data = grouped ? await read() : changed;
      setState({ kind: "ready", data });
      setFeedback({ error: false, text: "报关资料已从 NS 下载并保存到共享盘。" });
    } catch (error) {
      setFeedback({ error: true, text: error instanceof Error ? error.message : "下载失败，可稍后重试" });
      setRefresh((n) => n + 1);
    } finally {
      setBusy(null);
    }
  }
  // 通知组件只收集输入；请求在页面发起，结果以后端返回的任务详情为准。
  async function saveNotification(draft: NotificationDraft) {
    const data = grouped
      ? await saveSupplierTaskNotification(id, draft, detail?.scopeRevision || "")
      : await saveTaskNotification(id, draft);
    setState({ kind: "ready", data });
    setFeedback({ error: false, text: "通知已保存，尚未向企微发送。" });
  }
  async function recordNotification(record: NotificationRecord) {
    const data = grouped
      ? await recordSupplierTaskNotification(id, record, detail?.scopeRevision || "")
      : await recordTaskNotification(id, record);
    setState({ kind: "ready", data });
    setFeedback({ error: false, text: "已保存人工发送登记，任务进入等待收票。" });
  }

  async function closeLine(lineId: string, body: ClosureRequest) {
    if (busy) return false;
    setBusy(lineId);
    setFeedback(null);
    try {
      const sourceId = detail?.lines.find((line) => line.id === lineId)?.taskId || id;
      const changed = await closeTaskLine(sourceId, lineId, body);
      setState({ kind: "ready", data: grouped ? await read() : changed });
      setFeedback({ error: false, text: "差异结束决定已登记。" });
      return true;
    } catch (error) {
      setFeedback({ error: true, text: error instanceof Error ? error.message : "登记失败，请刷新后核实" });
      return false;
    } finally {
      setBusy(null);
    }
  }

  if (state.kind === "loading") return <Skeleton label="正在加载任务" />;
  if (state.kind === "error")
    return (
      <Card>
        <ErrorState
          title="任务暂时无法加载"
          message={state.message}
          action={
            <Button
              onClick={() => {
                setState({ kind: "loading" });
                setRefresh((n) => n + 1);
              }}
            >
              重新加载
            </Button>
          }
        />
      </Card>
    );
  const data = state.data;
  const step = data.steps.find((item) => item.key === section);
  const superseded = data.sourceStatus === "superseded";
  const taskScope: TaskUploadScope = grouped
    ? { taskId: id, memberIds: (data.memberTasks ?? []).map((task) => task.id), completed }
    : { taskId: id };
  const invoiceUpload = (label: string) =>
    renderInvoiceUpload?.({
      disabled: busy !== null || !data.invoiceFiles?.upload.allowed,
      onUploaded: () => setRefresh((value) => value + 1),
      taskScope,
      label,
    });
  return (
    <div className="it-page itd-page">
      <LiveRefreshNotice error={live.error} />
      {data.task.predecessorTaskIds?.length > 0 && (
        <p className="itd-predecessors">
          前序任务：
          {data.task.predecessorTaskIds.map((previous) => (
            <Link key={previous} to={`${paths.tasks}/${previous}`}>
              {" "}
              #{previous}{" "}
            </Link>
          ))}
        </p>
      )}
      <TaskOverview detail={data} section={section} onNavigate={navigate} />

      <div className="itd-layout">
        <div className="itd-main">
          <Card className="itd-node" id={`task-${section}`} aria-labelledby="itd-node-title">
            <CardHeader
              title={
                <span id="itd-node-title">
                  <span className="itd-node__tag">{section === current ? "当前节点" : "查看节点"}</span>
                  {step?.label ?? "任务节点"}
                  {(section === "review" || section === "documents") && step?.state === "done" && (
                    <span className="itd-node__status">
                      <Badge tone="success">已完成</Badge>
                    </span>
                  )}
                </span>
              }
              description={section === current ? data.task.reason : step?.description}
              actions={
                section === "documents" ? (
                  <Button size="sm" onClick={() => navigate("notification")}>
                    前往通知供应商
                  </Button>
                ) : section !== current ? (
                  <Button size="sm" onClick={() => navigate(current)}>
                    回到当前节点
                  </Button>
                ) : undefined
              }
            />
            <CardContent>
              {feedback && (
                <p className="itd-feedback" role={feedback.error ? "alert" : "status"}>
                  {feedback.text}
                </p>
              )}
              {section === "review" && <TaskReview detail={data} />}
              {section === "documents" && (
                <TaskDocuments
                  detail={data}
                  busy={busy}
                  onPrepare={(orderId) => void prepare(orderId)}
                  onRetryDeclaration={(type, sourceId) => void retryDeclaration(type, sourceId)}
                  onUploadSigned={() => setUploading(true)}
                  onRevokeSigned={setRevoking}
                />
              )}
              {/* 通知组件常驻，保留企微发送状态的轮询；只在通知节点显示 */}
              <div hidden={section !== "notification"}>
                <TaskNotification
                  key={`${data.task.id}:${data.notification.revision}:${data.task.status}:${data.scopeRevision || ""}`}
                  detail={data}
                  onSave={saveNotification}
                  onRecord={recordNotification}
                  delivery={delivery}
                />
              </div>
              {section === "invoices" && (
                <NodeText title={data.notification.statusLabel}>
                  <p>
                    已收数量与含税金额由发票比对中已通过的分配汇总，不能手工修改；应开明细与收票进度在“发票比对”节点查看。
                  </p>
                  <dl className="itd-facts itd-facts--inline">
                    <div>
                      <dt>跟进人</dt>
                      <dd>{data.task.followupEmployee || "未指定"}</dd>
                    </div>
                    <div>
                      <dt>最近联系（北京时间）</dt>
                      <dd>{data.task.lastContactAt ? formatTime(data.task.lastContactAt) : "暂无记录"}</dd>
                    </div>
                  </dl>
                  <Button onClick={() => navigate("notification")}>查看通知与催票</Button>
                </NodeText>
              )}
              {section === "comparison" && (
                <div className="it-materials">
                  <NodeText title="发票比对">
                    <p>{data.compare.reason}</p>
                    {canMatch && (
                      <Link className="ui-button ui-button--secondary" to={paths.matching}>
                        前往发票比对
                      </Link>
                    )}
                  </NodeText>
                  <InvoiceFiles data={data.invoiceFiles} uploadAction={invoiceUpload("上传发票文件")} />
                </div>
              )}
              {section === "completion" && (
                <div className="itd-content">
                  <NodeText title={data.task.status === "completed" ? "任务已完成" : "补齐完结资料"}>
                    <p>
                      发票全部收齐（或按当前依据人工登记差异结束）且资料全部到齐后，任务自动完成。
                      {data.completion ? `资料情况：${data.completion.reason}。` : ""}
                    </p>
                  </NodeText>
                  <Button onClick={() => navigate("documents")}>查看合同与资料</Button>
                  <InvoiceFileCompletion data={data.invoiceFiles} onView={() => navigate("comparison")} />
                </div>
              )}
            </CardContent>
          </Card>

          {section === "comparison" && (
            <TaskReceiptCard detail={data} onNotification={() => navigate("notification")} />
          )}

          {section === "comparison" && (
            <Card aria-labelledby="itd-lines-title">
              <CardHeader
                title={<span id="itd-lines-title">应开明细与收票进度</span>}
                description={
                  data.task.businessLine === "ecommerce"
                    ? "逐行显示海关审核冻结的采购来源，合并后的合同行可在「资料准备」查看。"
                    : "按财务审核时冻结的数量和金额跟进；已收由比对通过的发票自动汇总"
                }
              />
              <CardContent>
                <TaskLines lines={data.lines} busy={!!busy} open onClose={closeLine} />
              </CardContent>
            </Card>
          )}
        </div>

        <aside className="itd-aside" aria-label="资料与记录">
          <Card aria-labelledby="itd-docs-title">
            <CardHeader
              title={<span id="itd-docs-title">完结资料</span>}
              description={
                data.task.businessLine === "ecommerce"
                  ? "子采购合同随通知生成，收票后需补齐回签合同。"
                  : "子采购合同、报关单、销售合同、报关发票（NS 下载）、回签合同、进项发票文件"
              }
            />
            <CardContent>
              {data.completion ? (
                data.completion.missing.length ? (
                  <ul className="itd-missing">
                    {data.completion.missing.map((name) => (
                      <li key={name}>
                        <span aria-hidden="true">!</span>
                        尚缺：{name}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="itd-ready">
                    ✓ {data.task.businessLine === "ecommerce" ? "回签合同已齐" : "合同与报关资料已齐"}
                  </p>
                )
              ) : (
                <p className="it-help">资料情况待获取</p>
              )}
              <InvoiceFileCompletion
                data={data.invoiceFiles}
                onView={() => navigate("comparison")}
                uploadAction={invoiceUpload("上传进项发票文件")}
              />
              <div className="itd-aside__actions">
                <Button size="sm" onClick={() => navigate("documents")}>
                  查看合同与资料
                </Button>
                <Button size="sm" disabled={superseded} onClick={() => setUploading(true)}>
                  上传回签合同
                </Button>
              </div>
            </CardContent>
          </Card>
          <Card aria-labelledby="itd-history-title">
            <CardHeader title={<span id="itd-history-title">流转记录</span>} />
            <CardContent>
              <TaskHistory detail={data} />
            </CardContent>
          </Card>
          <Card aria-labelledby="itd-info-title">
            <CardHeader title={<span id="itd-info-title">任务信息</span>} />
            <CardContent>
              <dl className="itd-facts">
                <div>
                  <dt>审核来源环境</dt>
                  <dd>{data.task.account}</dd>
                </div>
                <div>
                  <dt>原件下载环境</dt>
                  <dd>{data.downloadEnvironment || "未配置"}</dd>
                </div>
                <div>
                  <dt>任务生成时间（北京时间）</dt>
                  <dd>{formatTime(data.task.createdAt)}</dd>
                </div>
                <div>
                  <dt>依据说明</dt>
                  <dd>{data.sourceMessage}</dd>
                </div>
              </dl>
            </CardContent>
          </Card>
        </aside>
      </div>

      {revoking && (
        <SignedRevokeDialog
          contract={revoking}
          onClose={() => setRevoking(null)}
          onRevoked={(message) => {
            setFeedback({ error: false, text: message });
            setRevoking(null);
            setRefresh((n) => n + 1);
          }}
        />
      )}
      {uploading && (
        <SignedContractUpload
          taskScope={taskScope}
          onClose={(changed) => {
            setUploading(false);
            if (changed) setRefresh((n) => n + 1);
          }}
        />
      )}
    </div>
  );
}

function NodeText({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="itd-node-text">
      <h3>{title}</h3>
      {children}
    </div>
  );
}
