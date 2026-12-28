import { useState } from "react";
import { useSearchParams } from "react-router";
import {
  Button,
  Badge,
  Card,
  CardFooter,
  CardHeader,
  DataTable,
  EmptyState,
  ErrorState,
  Field,
  LiveRefreshNotice,
  SearchLandingNotice,
  Pagination,
  Segmented,
  Skeleton,
  type Column,
} from "../../../shared/components/ui";
import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { hasCriteria, landsOnAll, useSearchLanding } from "../../../shared/hooks/useSearchLanding";
import type { ReviewLinks } from "../approval-progress";
import {
  ApprovalNextAction,
  ApprovalProgressDetail,
  ApprovalStatusBadge,
  InvoiceProgress,
} from "../components/ApprovalProgressCells";
import { EcommerceReviewDetails, EcommerceFinanceDialog } from "../components/EcommerceReviewDetails";
import { EcommerceReviewStats } from "../components/EcommerceReviewStats";
import { FinanceIcon } from "../components/FinanceIcon";
import { FinanceSearchForm } from "../components/FinanceSearchForm";
import { ReviewListToolbar } from "../components/ReviewListToolbar";
import {
  queryEcommerceReview,
  type EcommerceReviewQuery,
  type EcommerceReviewResult,
  type EcommerceReviewStatus,
  type EcommerceReviewSummary,
} from "../ecommerce-review-api";
import {
  ecommerceReviewLabels,
  ecommerceReviewStatus,
  readEcommerceFilters,
} from "../ecommerce-review-filters";
import "../components/review.css";

type State =
  | { kind: "loading" }
  | { kind: "ready"; data: EcommerceReviewResult }
  | { kind: "error"; message: string };

const STATUS_TABS = [
  { value: "all", label: "全部报关单" },
  { value: "waiting_review", label: "待审核" },
  { value: "finance_approved", label: "审核通过" },
] as const;
const DETAIL_STATUSES = Object.keys(ecommerceReviewLabels)
  .map(ecommerceReviewStatus)
  .filter((status) => !STATUS_TABS.some(({ value }) => value === status));

export function EcommerceReviewPage({ links }: { links?: ReviewLinks }) {
  const [selected, setSelected] = useState<EcommerceReviewSummary | null>(null);
  const customs = links?.customs;
  const pageLinks = {
    ...links,
    customs: customs
      ? (number: string, importing?: boolean) => customs(number, importing, "ecommerce")
      : undefined,
  };
  function toggle(id: string) {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  const [params, setParams] = useSearchParams();
  const query = readEcommerceFilters(params);
  const [state, setState] = useState<State>({ kind: "loading" });
  const [counts, setCounts] = useState<EcommerceReviewResult["counts"]>();
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set());
  const [reload, setReload] = useState(0);
  const landing = useSearchLanding<EcommerceReviewStatus>(query.status);
  const live = useLiveQuery({
    queryKey: JSON.stringify([query, reload]),
    read: (signal) => queryEcommerceReview(query, signal),
    start: () => setState({ kind: "loading" }),
    receive: (data) => {
      setState({ kind: "ready", data });
      setCounts(data.counts);
      const target = landing.settle(landsOnAll(query.status, "all", data.total, data.counts.all));
      if (target) change({ status: target });
    },
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "查询失败，请稍后重试" }),
  });

  function change(patch: Partial<EcommerceReviewQuery>) {
    setExpanded(new Set());
    const next = new URLSearchParams(params);
    next.delete("purchaseOrderNo");
    const values = { ...query, page: 1, ...patch };
    for (const [key, value] of Object.entries(values)) {
      if (!value || (key === "page" && value === 1) || (key === "status" && value === "all")) {
        next.delete(key);
      } else {
        next.set(key, String(value));
      }
    }
    // 条件没有变化时地址不变，需另行触发重新读取
    if (next.toString() === params.toString()) refresh();
    else setParams(next, { replace: true, preventScrollReset: true });
  }
  const refresh = () => setReload((version) => version + 1);
  const select = (status: EcommerceReviewStatus) => {
    landing.reset();
    change({ status });
  };
  const busy = state.kind === "loading";
  const columns: Column<EcommerceReviewSummary>[] = [
    {
      key: "container",
      header: "柜号",
      render: (row) => (
        <button
          type="button"
          className="fr-declaration-toggle"
          aria-expanded={expanded.has(row.id)}
          aria-controls={expanded.has(row.id) ? `ecommerce-declaration-${row.id}` : undefined}
          aria-label={`柜号 ${row.containerNo}，报关单 ${row.declarationNo}`}
          onClick={() => toggle(row.id)}
        >
          <span className={`fr-chevron${expanded.has(row.id) ? " open" : ""}`}>
            <FinanceIcon kind="chevron" />
          </span>
          <strong>{row.containerNo || "—"}</strong>
        </button>
      ),
    },
    { key: "declaration", header: "真实报关单号", render: (row) => row.declarationNo || "—" },
    { key: "title", header: "申报抬头", render: (row) => row.title || "—" },
    { key: "loading", header: "实际装柜日期", render: (row) => row.loadingDate || "—" },
    {
      key: "purchase",
      header: "子采购明细",
      render: (row) =>
        row.orderCount ? `${row.orderCount} 张子采购单 · ${row.purchaseLineCount} 条原始采购行` : "—",
    },
    {
      key: "finance",
      header: "财务审核",
      width: "100px",
      render: (row) => <ApprovalStatusBadge value={row.approvalProgress.finance} />,
    },
    {
      key: "customs",
      header: "海关审核",
      width: "110px",
      render: (row) => <ApprovalStatusBadge value={row.approvalProgress.customs} />,
    },
    {
      key: "progress",
      header: "开票进度",
      width: "18%",
      render: (row) => (
        <>
          <InvoiceProgress progress={row.approvalProgress} showReason />
          {row.anomalyReason && (
            <div className="fr-invoice-progress">
              <Badge tone="warning">异常</Badge>
              {row.anomalyReason !== row.approvalProgress.reason && <small>{row.anomalyReason}</small>}
            </div>
          )}
        </>
      ),
    },
    {
      key: "next",
      header: "下一步",
      align: "right",
      width: "208px",
      render: (row) => (
        <div className="fr-declaration-action">
          <ApprovalNextAction
            progress={row.approvalProgress}
            page="finance"
            declarationNo={row.declarationNo}
            links={pageLinks}
            canReview
            onReview={() => setSelected(row)}
            localAction={
              row.approvalProgress.supplement && (
                <Button variant="primary" size="sm" onClick={() => setSelected(row)}>
                  补做财务审核
                </Button>
              )
            }
            expanded={expanded.has(row.id)}
            onDetails={() => toggle(row.id)}
          />
        </div>
      ),
    },
  ];

  return (
    <div className="fr-page">
      {selected && (
        <EcommerceFinanceDialog row={selected} onClose={() => setSelected(null)} onRefresh={refresh} />
      )}
      <LiveRefreshNotice error={live.error} />
      {counts && (
        <EcommerceReviewStats counts={counts} selected={query.status} busy={busy} onSelect={select} />
      )}
      <Card className="fr-panel">
        <CardHeader
          className="fr-ecommerce-list-heading"
          title="电商报关单"
          actions={
            <Segmented
              label="按审核状态筛选"
              value={query.status}
              disabled={busy}
              options={STATUS_TABS.map((tab) => ({ ...tab, count: counts?.[tab.value] }))}
              onChange={select}
            />
          }
        />
        <FinanceSearchForm
          source="logistics"
          initial={{
            supplierName: query.supplierName,
            declarantName: query.declarantName,
            documentNo: query.documentNo,
            containerNo: query.containerNo,
            createdFrom: query.createdFrom,
            createdTo: query.createdTo,
          }}
          busy={busy}
          onSearch={(criteria) => change({ ...criteria, status: landing.submit(hasCriteria(criteria)) })}
        >
          <Field label="细分状态">
            <select
              value={DETAIL_STATUSES.includes(query.status) ? query.status : "all"}
              disabled={busy}
              onChange={(event) => select(ecommerceReviewStatus(event.target.value))}
            >
              <option value="all">不限细分状态</option>
              {DETAIL_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {ecommerceReviewLabels[status]}
                  {counts?.[status] === undefined ? "" : `（${counts[status]}）`}
                </option>
              ))}
            </select>
          </Field>
        </FinanceSearchForm>
        {state.kind === "loading" && <Skeleton label="正在读取电商报关单" />}
        {state.kind === "error" && (
          <ErrorState
            title="电商报关单暂时无法加载"
            message={state.message}
            action={<Button onClick={refresh}>重新查询</Button>}
          />
        )}
        {state.kind === "ready" && (
          <div className="fr-preview">
            {landing.landed && (
              <SearchLandingNotice
                from={ecommerceReviewLabels[landing.landed.from]}
                to={ecommerceReviewLabels[landing.landed.to]}
                subject="报关单"
              />
            )}
            <ReviewListToolbar
              summary={`本页 ${state.data.items.length} 张报关单 · 共 ${state.data.total} 张`}
            >
              <Button
                variant="ghost"
                size="sm"
                disabled={!state.data.items.length}
                onClick={() => setExpanded(new Set(state.data.items.map((row) => row.id)))}
              >
                全部展开
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={!expanded.size}
                onClick={() => setExpanded(new Set())}
              >
                全部收起
              </Button>
              <Button size="sm" onClick={refresh}>
                刷新列表
              </Button>
            </ReviewListToolbar>
            {state.data.items.length ? (
              <DataTable
                label="电商报关单列表"
                minWidth={1240}
                columns={columns}
                rows={state.data.items}
                rowKey={(row) => row.id}
                rowTone={(row) => (expanded.has(row.id) ? "accent" : undefined)}
                renderDetails={(row) =>
                  expanded.has(row.id) ? (
                    <div id={`ecommerce-declaration-${row.id}`}>
                      <ApprovalProgressDetail
                        progress={row.approvalProgress}
                        page="finance"
                        declarationNo={row.declarationNo}
                        links={pageLinks}
                      />
                      <EcommerceReviewDetails
                        key={`${row.sourceVersion}:${row.purchaseLineCount}:${row.approvalProgress.status}`}
                        id={row.id}
                      />
                    </div>
                  ) : null
                }
              />
            ) : (
              <EmptyState title="没有符合条件的电商报关单" description="请调整查询条件或切换审核状态。" />
            )}
            <CardFooter>
              <Pagination
                label="电商报关单分页"
                unit="张"
                total={state.data.total}
                page={state.data.page}
                pageCount={state.data.pages}
                pageSize={state.data.pageSize}
                pageSizes={[10, 20, 50]}
                onPageChange={(page) => change({ page })}
                onPageSizeChange={(pageSize) => change({ pageSize })}
              />
            </CardFooter>
          </div>
        )}
      </Card>
    </div>
  );
}
