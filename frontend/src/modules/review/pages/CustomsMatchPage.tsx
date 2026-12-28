import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { hasCriteria, landsOnAll, useSearchLanding } from "../../../shared/hooks/useSearchLanding";
import { LiveRefreshNotice, SearchLandingNotice } from "../../../shared/components/ui";
import { useState } from "react";
import { useSearchParams } from "react-router";
import {
  BusinessLineFilter,
  Button,
  Card,
  CardFooter,
  CardHeader,
  EmptyState,
  ErrorState,
  PageHeaderControls,
  Pagination,
  Segmented,
  Skeleton,
} from "../../../shared/components/ui";
import { CustomsApproveDialog } from "../components/CustomsApproveDialog";
import { CustomsImportDialog } from "../components/CustomsImportDialog";
import { CustomsImportJobs } from "../components/CustomsImportJobs";
import { useCustomsImports } from "../useCustomsImports";
import { CustomsReceiptRow } from "../components/CustomsReceiptRow";
import { CustomsSearchForm, DIFFERENCE_COUNTS, DIFFERENCE_LABELS } from "../components/CustomsSearchForm";
import { CustomsStats } from "../components/CustomsStats";
import { ReviewListToolbar } from "../components/ReviewListToolbar";
import { queryCustomsReceipts } from "../customs-api";
import { customsQueryFromParams, customsSearchParams } from "../customs-query-state";
import type { ReviewLinks } from "../approval-progress";
import type {
  CustomsCounts,
  CustomsFilter,
  CustomsReceipt,
  CustomsReceiptList,
  CustomsReceiptQuery,
} from "../customs-types";
import "../components/review.css";
import "../components/customs-match.css";

type ListState =
  | { kind: "loading" }
  | { kind: "ready"; result: CustomsReceiptList }
  | { kind: "error"; message: string };

const FILTERS: readonly { value: CustomsFilter; label: string; count: (c: CustomsCounts) => number }[] = [
  { value: "all", label: "全部", count: (c) => c.receipts },
  { value: "matched", label: "一致", count: (c) => c.matched },
  { value: "different", label: "有差异", count: (c) => c.different },
  { value: "ns_missing", label: "来源待处理", count: (c) => c.nsMissing },
  { value: "approved", label: "已审核通过", count: (c) => c.approved },
];
const statusLabel = (status: CustomsFilter) =>
  FILTERS.find((filter) => filter.value === status)?.label ?? "全部";
const TITLES: Record<CustomsFilter, string> = {
  all: "海关回执列表",
  matched: "海关回执 · 一致",
  different: "海关回执 · 有差异",
  ns_missing: "海关回执 · 来源待处理",
  approved: "海关回执 · 已审核通过",
};
const COLUMN_WIDTHS = [14, 10, 11, 11, 13, 11, 7, 7, 8];
const BATCH_WIDTHS = [3, 14, 10, 10, 11, 12, 10, 7, 7, 8];

/** 海关审核沿用财务核对的查询、列表工具栏、批量选择和行操作布局。 */
export function CustomsMatchPage({ links, canImport = false }: { links?: ReviewLinks; canImport?: boolean }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [query, setQuery] = useState<CustomsReceiptQuery>(() => customsQueryFromParams(searchParams));
  const [state, setState] = useState<ListState>({ kind: "loading" });
  const [counts, setCounts] = useState<CustomsCounts | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [expanded, setExpanded] = useState<number[]>([]);
  const [importing, setImporting] = useState(canImport && searchParams.get("importReceipt") === "1");
  const [batch, setBatch] = useState(false);
  const [selection, setSelection] = useState<number[]>([]);
  const [approval, setApproval] = useState<CustomsReceipt[] | null>(null);

  const landing = useSearchLanding<CustomsFilter>(query.status);

  const live = useLiveQuery({
    start: () => setState({ kind: "loading" }),
    queryKey: JSON.stringify([query, refresh]),
    paused: importing || approval !== null || selection.length > 0,
    read: (signal) => queryCustomsReceipts(query, signal),
    receive: (result, background) => {
      setState({ kind: "ready", result });
      setCounts(result.counts);
      if (!background) {
        setSelection([]);
        setExpanded(
          result.items
            .filter((item) => query.exactDeclarationNo || item.status === "different")
            .map((item) => item.id),
        );
      }
      // 概况张数不含差异类型条件；选了差异类型时按该类型的张数判断
      const everything = query.difference
        ? DIFFERENCE_COUNTS[query.difference](result.counts)
        : result.counts.receipts;
      const target = landing.settle(landsOnAll(query.status, "all", result.total, everything));
      if (target) {
        setSearchParams((current) => customsSearchParams(current, query, target), { replace: true });
        showStatus(target);
      }
    },
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "加载失败，请稍后重试" }),
  });

  const busy = state.kind === "loading" || !!approval;
  const items = state.kind === "ready" ? state.result.items : [];
  const selectable = items.filter((item) => item.approval.allowed);
  const chosen = selectable.filter((item) => selection.includes(item.id));
  const showStatus = (status: CustomsFilter) => setQuery((current) => ({ ...current, status, page: 1 }));
  const setStatus = (status: CustomsFilter) => {
    landing.reset();
    showStatus(status);
  };
  const reload = () => setRefresh((value) => value + 1);
  const imports = useCustomsImports(reload, canImport);
  return (
    <div className="fr-page cm-page">
      <LiveRefreshNotice error={live.error} />
      {canImport && !importing && <CustomsImportJobs jobs={imports.jobs} error={imports.error} />}
      {counts && <CustomsStats counts={counts} value={query.status} onSelect={setStatus} />}
      <PageHeaderControls>
        <BusinessLineFilter
          value={query.businessLine}
          disabled={busy}
          onChange={(businessLine) => {
            landing.reset();
            setSearchParams(
              (current) => {
                const next = new URLSearchParams(current);
                if (businessLine !== "all") next.set("businessLine", businessLine);
                else next.delete("businessLine");
                return next;
              },
              { replace: true },
            );
            setQuery((current) => ({ ...current, businessLine, page: 1 }));
          }}
        />
      </PageHeaderControls>
      <Card className="fr-panel">
        <CardHeader
          title={
            query.difference
              ? `${TITLES[query.status]} · ${DIFFERENCE_LABELS[query.difference]}`
              : TITLES[query.status]
          }
          actions={
            <div className="cm-actions">
              <Segmented
                label="按比对及审核状态筛选"
                value={query.status}
                disabled={busy}
                options={FILTERS.map((filter) => ({
                  value: filter.value,
                  label: filter.label,
                  count: counts ? filter.count(counts) : undefined,
                }))}
                onChange={setStatus}
              />
              {canImport && (
                <Button variant="primary" disabled={busy} onClick={() => setImporting(true)}>
                  导入海关回执
                </Button>
              )}
            </div>
          }
        />
        <CustomsSearchForm
          busy={busy}
          counts={counts}
          initial={query}
          onSearch={(criteria) => {
            const status = landing.submit(hasCriteria(criteria));
            setSearchParams((current) => customsSearchParams(current, criteria, status), {
              replace: true,
            });
            setQuery((current) => ({
              ...current,
              ...criteria,
              status,
              page: 1,
              exactDeclarationNo:
                criteria.declarationNo === current.exactDeclarationNo ? current.exactDeclarationNo : "",
            }));
            reload();
          }}
        />
        <div className="fr-preview">
          {landing.landed && state.kind === "ready" && (
            <SearchLandingNotice
              from={statusLabel(landing.landed.from)}
              to={statusLabel(landing.landed.to)}
              subject="海关回执"
            />
          )}
          {state.kind === "ready" && (
            <ReviewListToolbar
              summary={
                <>
                  本页 {items.length} 张海关回执
                  {batch && (
                    <>
                      {" "}
                      · 已勾选 <b>{chosen.length}</b> 张（本页可审核 {selectable.length} 张）
                    </>
                  )}
                </>
              }
            >
              <Button
                variant="ghost"
                size="sm"
                disabled={busy}
                onClick={() => setExpanded(items.map((item) => item.id))}
              >
                全部展开
              </Button>
              <Button variant="ghost" size="sm" disabled={busy} onClick={() => setExpanded([])}>
                全部收起
              </Button>
              <Button size="sm" disabled={busy} onClick={reload}>
                刷新列表
              </Button>
              {batch ? (
                <>
                  <Button
                    size="sm"
                    disabled={busy}
                    onClick={() => {
                      setBatch(false);
                      setSelection([]);
                    }}
                  >
                    取消批量
                  </Button>
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={busy || !chosen.length}
                    onClick={() => setApproval(chosen)}
                  >
                    确认审核通过（{chosen.length}）
                  </Button>
                </>
              ) : (
                <Button
                  size="sm"
                  variant="primary"
                  disabled={busy || !selectable.length}
                  title={!selectable.length ? "本页没有可审核的海关回执" : undefined}
                  onClick={() => {
                    setBatch(true);
                    setSelection([]);
                  }}
                >
                  批量审核通过
                </Button>
              )}
            </ReviewListToolbar>
          )}
          <ReceiptList
            links={links}
            state={state}
            busy={busy}
            expanded={expanded}
            onToggle={(id) =>
              setExpanded((current) =>
                current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
              )
            }
            onRetry={reload}
            onImport={canImport ? () => setImporting(true) : undefined}
            batch={batch}
            selection={selection}
            onSelect={(id, checked) =>
              setSelection((current) =>
                checked ? [...current, id] : current.filter((value) => value !== id),
              )
            }
            onSelectAll={(checked) => setSelection(checked ? selectable.map((item) => item.id) : [])}
            onApprove={(item) => setApproval([item])}
          />
          {state.kind === "ready" && state.result.total > 0 && (
            <CardFooter>
              <Pagination
                label="海关回执分页"
                unit="张"
                total={state.result.total}
                page={state.result.page}
                pageCount={state.result.pages}
                pageSize={state.result.pageSize}
                pageSizes={[10, 20, 50]}
                disabled={busy}
                onPageChange={(page) => setQuery((current) => ({ ...current, page }))}
                onPageSizeChange={(pageSize) => setQuery((current) => ({ ...current, page: 1, pageSize }))}
              />
            </CardFooter>
          )}
        </div>
      </Card>
      {canImport && importing && (
        <CustomsImportDialog
          declarationNo={query.exactDeclarationNo}
          jobs={imports.jobs}
          progressError={imports.error}
          onQueued={imports.queued}
          onClose={() => setImporting(false)}
        />
      )}
      {approval && (
        <CustomsApproveDialog
          items={approval}
          onChanged={() => {
            setSelection([]);
            reload();
          }}
          onClose={() => setApproval(null)}
        />
      )}
    </div>
  );
}

function ReceiptList({
  links,
  state,
  busy,
  expanded,
  onToggle,
  onRetry,
  onImport,
  batch,
  selection,
  onSelect,
  onSelectAll,
  onApprove,
}: {
  links?: ReviewLinks;
  state: ListState;
  busy: boolean;
  expanded: number[];
  onToggle: (id: number) => void;
  onRetry: () => void;
  onImport?: () => void;
  batch: boolean;
  selection: number[];
  onSelect: (id: number, checked: boolean) => void;
  onSelectAll: (checked: boolean) => void;
  onApprove: (item: CustomsReceipt) => void;
}) {
  if (state.kind === "loading") return <Skeleton label="正在读取海关回执与比对结果" />;
  if (state.kind === "error")
    return (
      <ErrorState
        title="海关回执暂时无法加载"
        message={state.message}
        action={<Button onClick={onRetry}>重新查询</Button>}
      />
    );
  const { result } = state;
  if (!result.items.length)
    return result.counts.receipts === 0 ? (
      <EmptyState
        title="还没有导入海关回执"
        description="导入单一窗口导出的报关单明细后，系统按出口报关单号自动比对 NS 报关单。"
        action={
          onImport && (
            <Button variant="primary" onClick={onImport}>
              导入海关回执
            </Button>
          )
        }
      />
    ) : (
      <EmptyState title="没有符合条件的海关回执" description="请调整查询条件或状态筛选。" />
    );
  const selectable = result.items.filter((item) => item.approval.allowed);
  const allChosen = selectable.length > 0 && selectable.every((item) => selection.includes(item.id));
  return (
    <div
      className="fr-declaration-scroll"
      role="region"
      aria-label="海关回执列表，可横向滚动"
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- 原生宽表区域需支持键盘聚焦及横向滚动。
      tabIndex={0}
    >
      <table className="fr-declaration-table">
        <caption className="fr-sr-only">海关回执主行，展开查看 NS 报关行与海关项的明细比对</caption>
        <colgroup>
          {(batch ? BATCH_WIDTHS : COLUMN_WIDTHS).map((width, index) => (
            <col key={index} style={{ width: `${width}%` }} />
          ))}
          <col className="fr-next-action-column" />
        </colgroup>
        <thead>
          <tr>
            {batch && (
              <th scope="col" className="fr-check-cell">
                {selectable.length > 0 && (
                  <input
                    type="checkbox"
                    checked={allChosen}
                    aria-label="选择当前页全部可审核的海关回执"
                    disabled={busy}
                    onChange={(event) => onSelectAll(event.target.checked)}
                  />
                )}
              </th>
            )}
            <th scope="col" className="fr-toggle-heading">
              出口报关单号
            </th>
            <th scope="col" className="cm-centered-cell">
              回执信息
            </th>
            <th scope="col" className="cm-centered-cell">
              抬头
            </th>
            <th scope="col" className="cm-centered-cell">
              出口合同号
            </th>
            <th scope="col">境外收货人（海关回执）</th>
            <th scope="col">明细比对</th>
            <th scope="col">财务审核</th>
            <th scope="col">海关审核</th>
            <th scope="col">开票进度</th>
            <th scope="col" className="fr-declaration-action">
              下一步
            </th>
          </tr>
        </thead>
        {result.items.map((receipt) => (
          <CustomsReceiptRow
            key={receipt.id}
            receipt={receipt}
            links={links}
            open={expanded.includes(receipt.id)}
            busy={busy}
            onToggle={() => onToggle(receipt.id)}
            batch={batch}
            selected={selection.includes(receipt.id)}
            onSelect={(checked) => onSelect(receipt.id, checked)}
            onApprove={() => onApprove(receipt)}
          />
        ))}
      </table>
    </div>
  );
}
