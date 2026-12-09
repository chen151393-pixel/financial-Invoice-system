import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { LiveRefreshNotice } from "../../../shared/components/ui";
import { useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { paths } from "../../../app/paths";
import {
  Alert,
  Button,
  BusinessLineFilter,
  Card,
  CardFooter,
  CardHeader,
  EmptyState,
  ErrorState,
  Pagination,
  PageHeaderControls,
  Skeleton,
  Segmented,
} from "../../../shared/components/ui";
import { queryTaskBoard } from "../api/board";
import { recordNotificationGroups } from "../api/task";
import { BoardNodeCards } from "../components/BoardNodeCards";
import { BoardTaskItem } from "../components/BoardTaskItem";
import { NotifyBatchDialog } from "../components/NotifyBatchDialog";
import { SignedContractUpload } from "../components/SignedContractUpload";
import { BoardSearch } from "../components/BoardSearch";
import { readBoardQuery, writeBoardQuery } from "../hooks/board-query";
import type { NotifyBatchGroup, NotifyGroupBatchResult, TaskBoard, TaskBoardQuery } from "../types/board";
import { stageLabels } from "../types/task";
import "./task-board.css";

type Remote = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: TaskBoard };
// 批量登记弹窗：打开时固定本次任务，提交后保留逐任务结果直到关闭
type NotifyBatch = {
  items: NotifyBatchGroup[];
  groupBy: "supplier" | "declaration";
  busy: boolean;
  result: NotifyGroupBatchResult | null;
  error: string;
};

/**
 * 开票跟进：节点卡片筛选，列表卡片内含查询栏与任务卡片；单项处理进入详情。
 * 回签合同支持批量上传；点击批量登记后，才能勾选本页线下已通知的任务。
 */
export function TaskBoardPage({
  renderInvoiceUpload,
}: {
  renderInvoiceUpload?: (options: { disabled: boolean; onUploaded: () => void }) => ReactNode;
}) {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = useMemo(() => readBoardQuery(searchParams), [searchParams]);
  const [state, setState] = useState<Remote>({ kind: "loading" });
  // 最近一次成功结果的分区与供应商选项；重新查询时保留，避免分区闪烁
  const [last, setLast] = useState<TaskBoard | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [uploading, setUploading] = useState(false);
  // 本页勾选的任务 ID；查询条件、分页变化或重新加载后清空，避免登记看不到的任务
  const [selected, setSelected] = useState<string[]>([]);
  const [selecting, setSelecting] = useState(false);
  const [batch, setBatch] = useState<NotifyBatch | null>(null);

  const live = useLiveQuery({
    queryKey: JSON.stringify([query, refresh]),
    paused: uploading || selecting || batch !== null,
    start: () => setState({ kind: "loading" }),
    read: (signal) => queryTaskBoard(query, signal),
    receive: (data) => {
      setState({ kind: "ready", data });
      setLast(data);
    },
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "开票任务加载失败" }),
  });

  function change(patch: Partial<TaskBoardQuery>) {
    setState({ kind: "loading" });
    exitSelection();
    const next = { ...query, page: 1, ...patch };
    setSearchParams(writeBoardQuery(next), { replace: true });
    setRefresh((n) => n + 1);
  }
  function reload() {
    setState({ kind: "loading" });
    exitSelection();
    setRefresh((n) => n + 1);
  }
  function exitSelection() {
    setSelecting(false);
    setSelected([]);
  }
  function toggle(id: string) {
    setSelected((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
    );
  }
  async function recordBatch(note: string, notifiedOn: string) {
    if (!batch) return;
    const { items, groupBy } = batch;
    setBatch({ items, groupBy, busy: true, result: null, error: "" });
    try {
      const result = await recordNotificationGroups(
        groupBy,
        items.map(({ id, scopeRevision }) => ({ id, scopeRevision })),
        note,
        notifiedOn,
      );
      setBatch({ items, groupBy, busy: false, result, error: "" });
    } catch (error) {
      // 写操作不自动重试；结果不明时关闭后刷新列表核实
      const message = error instanceof Error ? error.message : "批量登记请求失败";
      setBatch({
        items,
        groupBy,
        busy: false,
        result: null,
        error: `${message}；部分任务可能已登记，请关闭后核实列表再操作。`,
      });
    }
  }
  function closeBatch() {
    const changed = Boolean(batch && (batch.result || batch.error));
    setBatch(null);
    if (changed) reload();
  }
  function showAll() {
    change({
      supplierName: "",
      recordNo: "",
      purchaseOrderNo: "",
      keyword: "",
      supplierId: "",
      node: "",
      stage: "",
      createdFrom: "",
      createdTo: "",
    });
  }

  const candidate = state.kind === "ready" ? state.data : last;
  const board = candidate?.businessLine && candidate.businessLine !== query.businessLine ? null : candidate;
  const busy = state.kind === "loading" || (state.kind === "ready" && !board);
  const unavailable = board?.availability?.allowed === false;
  const nodeLabel = query.node
    ? (board?.nodes.find((node) => node.key === query.node)?.label ?? "任务")
    : query.stage
      ? "当前业务状态的任务"
      : "全部进行中";
  const scoped = Boolean(
    query.stage || query.createdFrom || query.createdTo || query.supplierId || query.keyword,
  );
  const searchValues = {
    supplierName: query.supplierName || "",
    recordNo: query.recordNo || "",
    purchaseOrderNo: query.purchaseOrderNo || "",
  };
  const filtered = Boolean(scoped || Object.values(searchValues).some(Boolean));
  // 后端允许登记的本页任务；勾选只在这些任务中生效
  const selectable =
    state.kind === "ready" && board && !unavailable
      ? state.data.items.filter((item) => item.notifyRecord.allowed)
      : [];
  const chosen = selectable.filter((item) => selected.includes(item.task.id));
  const chosenTargets = chosen.flatMap((item) => item.notifyTargets);
  const allChosen = selectable.length > 0 && chosen.length === selectable.length;

  return (
    <div className="tb">
      <PageHeaderControls>
        <BusinessLineFilter
          value={query.businessLine}
          disabled={busy || uploading || selecting || batch !== null}
          onChange={(businessLine) => change({ businessLine, supplierId: "", keyword: "" })}
        />
      </PageHeaderControls>
      <LiveRefreshNotice error={live.error} />
      {board && !unavailable ? (
        <BoardNodeCards
          nodes={board.nodes}
          openTotal={board.openTotal}
          value={query.node}
          showOpenTotal={!query.stage}
          onChange={(node) => !busy && change({ node })}
        />
      ) : (
        state.kind === "loading" && <Skeleton rows={1} label="正在汇总任务节点" />
      )}

      <Card className="tb-panel">
        <CardHeader
          title={<span id="tb-list-title">{nodeLabel}</span>}
          description={
            state.kind === "ready" && board && !unavailable
              ? `共 ${state.data.total} 个任务 · ${query.node === "done" ? "最新完成的在前" : "等待最久的在前"}`
              : undefined
          }
          actions={
            <>
              {selecting ? (
                <>
                  <Button size="sm" disabled={busy} onClick={exitSelection}>
                    取消批量
                  </Button>
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={busy || !chosenTargets.length}
                    onClick={() =>
                      setBatch({
                        items: chosen.map((item) => ({
                          id: item.task.id,
                          scopeRevision: item.notifyScopeRevision,
                          targets: item.notifyTargets,
                        })),
                        groupBy: query.groupBy || "supplier",
                        busy: false,
                        result: null,
                        error: "",
                      })
                    }
                  >
                    确认登记已通知（{chosenTargets.length}）
                  </Button>
                </>
              ) : (
                <Button
                  size="sm"
                  variant="primary"
                  disabled={busy || unavailable || !selectable.length}
                  title={!busy && !selectable.length ? "本页没有可登记已通知的任务" : undefined}
                  onClick={() => setSelecting(true)}
                >
                  批量登记已通知
                </Button>
              )}
              <Button size="sm" disabled={busy || unavailable} onClick={() => setUploading(true)}>
                批量上传回签合同
              </Button>
              {renderInvoiceUpload?.({ disabled: busy || unavailable, onUploaded: reload })}
            </>
          }
        />
        <BoardSearch
          values={searchValues}
          busy={busy}
          filtered={filtered}
          onSearch={(values) =>
            change({ ...values, supplierId: values.supplierName ? "" : query.supplierId, keyword: "" })
          }
          onClear={() =>
            change({
              supplierName: "",
              recordNo: "",
              purchaseOrderNo: "",
              keyword: "",
              supplierId: "",
              stage: "",
              createdFrom: "",
              createdTo: "",
            })
          }
          onRefresh={reload}
        />
        {board?.businessLine === "all" && board.availability && (
          <div className="tb-scope">
            <Alert tone="info" title="业务范围">
              {board.availability.reason}
            </Alert>
          </div>
        )}

        {scoped && (
          <div className="tb-scope">
            <Alert tone="info" title="已应用筛选范围">
              {query.supplierId && (
                <span>
                  供应商：
                  {board?.suppliers.find((item) => item.id === query.supplierId)?.name || query.supplierId}
                  。{" "}
                </span>
              )}
              {query.keyword && <span>旧版关键词：{query.keyword}。 </span>}
              {query.stage && (
                <span>
                  业务状态：
                  {Object.entries(stageLabels).find(([key]) => key === query.stage)?.[1] ?? query.stage}
                  。{" "}
                </span>
              )}
              {(query.createdFrom || query.createdTo) && (
                <span>
                  创建日期：{query.createdFrom || "未填写"} 至 {query.createdTo || "未填写"}。{" "}
                </span>
              )}
              <Button
                size="sm"
                onClick={() =>
                  change({ stage: "", createdFrom: "", createdTo: "", supplierId: "", keyword: "", node: "" })
                }
              >
                清除范围
              </Button>
            </Alert>
          </div>
        )}

        {uploading && (
          <SignedContractUpload
            onClose={(changed) => {
              setUploading(false);
              if (changed) reload();
            }}
          />
        )}
        {batch && (
          <NotifyBatchDialog
            items={batch.items}
            busy={batch.busy}
            result={batch.result}
            error={batch.error}
            onClose={closeBatch}
            onSubmit={(note, notifiedOn) => void recordBatch(note, notifiedOn)}
          />
        )}
        <div className="tb-view-mode">
          <Segmented
            label="开票任务展示方式"
            value={query.groupBy || "supplier"}
            options={[
              { value: "supplier", label: "按供应商合并" },
              { value: "declaration", label: "按报关单分开" },
            ]}
            disabled={busy}
            onChange={(groupBy) => change({ groupBy })}
          />
        </div>
        <section className="tb-list" aria-labelledby="tb-list-title">
          {state.kind === "loading" && <Skeleton label="正在读取开票任务" />}

          {selecting && selectable.length > 0 && (
            <div className="tb-select">
              <label className="tb-select__all">
                <input
                  type="checkbox"
                  checked={allChosen}
                  ref={(input) => {
                    if (input) input.indeterminate = chosen.length > 0 && !allChosen;
                  }}
                  onChange={() => setSelected(allChosen ? [] : selectable.map((item) => item.task.id))}
                />
                全选本页可登记项（{selectable.length} 项）
              </label>
              <span className="tb-select__hint" role="status">
                {chosen.length
                  ? `已选 ${chosen.length} 项，待登记 ${chosenTargets.length} 个任务`
                  : "可全选本页后逐项取消勾选，仅登记线下已通知的任务"}
              </span>
            </div>
          )}

          {state.kind === "error" && (
            <ErrorState
              title="开票任务暂时无法加载"
              message={state.message}
              action={<Button onClick={reload}>重新加载</Button>}
            />
          )}

          {state.kind === "ready" &&
            board &&
            (unavailable ? (
              <EmptyState title="电商开票流程尚未接入" description={board?.availability?.reason} />
            ) : state.data.items.length ? (
              state.data.items.map((item) => (
                <BoardTaskItem
                  key={item.task.id}
                  item={item}
                  selection={
                    selecting
                      ? {
                          checked: selected.includes(item.task.id),
                          disabled: false,
                          onToggle: () => toggle(item.task.id),
                        }
                      : undefined
                  }
                />
              ))
            ) : (
              <EmptyState
                title={
                  filtered
                    ? "当前条件下没有任务"
                    : query.node
                      ? `没有处于「${nodeLabel}」的任务`
                      : "还没有进行中的开票任务"
                }
                description={
                  filtered || query.node
                    ? "可切换节点或清除搜索条件查看其他任务。"
                    : "财务审核通过后按供应商、采购公司和币种自动生成开票任务。"
                }
                action={
                  filtered || query.node ? (
                    <Button onClick={showAll}>查看全部进行中</Button>
                  ) : (
                    <Link className="ui-button ui-button--secondary" to={paths.review}>
                      前往财务核对
                    </Link>
                  )
                }
              />
            ))}
        </section>

        {state.kind === "ready" && board && !unavailable && state.data.total > 0 && (
          <CardFooter>
            <Pagination
              label="开票任务分页"
              total={state.data.total}
              page={state.data.page}
              pageCount={state.data.pages}
              pageSize={state.data.pageSize}
              pageSizes={[10, 20, 50]}
              onPageChange={(page) => change({ page })}
              onPageSizeChange={(pageSize) => change({ pageSize })}
            />
          </CardFooter>
        )}
      </Card>

      <details className="tb-definitions">
        <summary>节点口径</summary>
        <p>
          六个节点与任务详情页一致，各按自身事实判断：资料准备看子采购合同是否全部保存到共享盘；通知供应商看最新通知是否已发送（人工登记或企微确认）；等待收票看是否收到发票；发票比对看全部任务行是否已结束；完成要求发票收齐且子采购合同、报关单、销售合同、发票、回签合同全部到齐。
        </p>
        <p>
          任务按“第一个未完成的节点”归入分区；发票可能先于合同或通知到达，此时停在较早的节点。分区计数覆盖全部筛选结果，不只本页。来源或开票依据变化的任务显示“暂不能推进”，需财务重新审核。查询和切换节点不会触发下载、通知或
          NS 写入。
        </p>
      </details>
    </div>
  );
}
