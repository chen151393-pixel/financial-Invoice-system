import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { hasCriteria, landsOnAll, useSearchLanding } from "../../../shared/hooks/useSearchLanding";
import { LiveRefreshNotice, SearchLandingNotice } from "../../../shared/components/ui";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { matchingInvoicePath } from "../../../app/paths";
import {
  Alert,
  Card,
  CardFooter,
  CardHeader,
  EmptyState,
  Pagination,
  Segmented,
  Skeleton,
} from "../../../shared/components/ui";
import {
  getInvoiceTotals,
  queryInvoiceMatchList,
  type InvoiceMatchFilters,
  type InvoiceMatchList,
  type InvoiceTotals,
  type MatchingSummary,
} from "../../matching/api";
import { getInvoice, getInvoiceStats } from "../api/invoice";
import { emptyFilters, InvoiceFilters } from "../components/InvoiceFilters";
import { InvoiceCharts } from "../components/InvoiceCharts";
import { InvoiceDetailDrawer } from "../components/InvoiceDetailDrawer";
import { InvoiceSummary } from "../components/InvoiceSummary";
import { InvoiceTable } from "../components/InvoiceTable";
import { InvoiceDetailRefresh } from "../components/InvoiceDetailRefresh";
import { GenerateSelected } from "../components/GenerateSelected";
import { useDetailRefresh } from "../hooks/useDetailRefresh";
import { useInvoiceAccounts } from "../hooks/useInvoiceAccounts";
import type { InvoiceDetail, InvoiceListResult, InvoiceStats } from "../types/invoice";
import "./invoice-list.css";

type MatchFilter = InvoiceMatchFilters["matchStatus"];
type Query = typeof emptyFilters & {
  matchStatus: MatchFilter;
  page: number;
  pageSize: number;
  version: number;
};

function distributionFilters(query: Query) {
  const filters = new URLSearchParams();
  for (const key of Object.keys(emptyFilters) as (keyof typeof emptyFilters)[])
    if (query[key]) filters.set(key, query[key]);
  return filters;
}

// 匹配状态分段：张数由后端按其他筛选条件统计，不随所选状态变化
const MATCH_OPTIONS: readonly [MatchFilter, string][] = [
  ["all", "全部"],
  ["confirmed", "已匹配"],
  ["partial", "部分匹配"],
  ["proposed", "待审核"],
  ["needs_review", "待复核"],
  ["none", "未匹配"],
  ["excluded", "不参与比对"],
];
const matchLabel = (status: MatchFilter) => MATCH_OPTIONS.find(([key]) => key === status)?.[1] ?? "全部";
const readMatch = (value: string | null): MatchFilter =>
  MATCH_OPTIONS.find(([key]) => key === value)?.[0] ?? "all";

// 批量重新匹配的结果说明；张数为本次提交的勾选张数，新增条数来自后端
function generatedMessage(invoices: number, created: number) {
  if (created === 0)
    return `已对勾选的 ${invoices} 张发票重新匹配，没有新增建议；仍未匹配的发票请在比对页人工关联，或等待对应子采购单完成财务审核。`;
  return `已对勾选的 ${invoices} 张发票重新匹配，新增 ${created} 条待审核建议（按子采购明细计），可切换到“待审核”查看。`;
}

export function InvoiceListPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [draft, setDraft] = useState(emptyFilters);
  const [query, setQuery] = useState<Query>({
    ...emptyFilters,
    // 匹配状态写入地址（?match=），刷新或分享链接后保持
    matchStatus: readMatch(searchParams.get("match")),
    page: 1,
    pageSize: 20,
    version: 0,
  });
  const [matchCounts, setMatchCounts] = useState<InvoiceMatchList<InvoiceListResult>["counts"] | null>(null);
  const [notice, setNotice] = useState("");
  const [data, setData] = useState<InvoiceListResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [matching, setMatching] = useState<Record<string, MatchingSummary>>({});
  const [totals, setTotals] = useState<InvoiceTotals | null>(null);
  const [totalsLoading, setTotalsLoading] = useState(true);
  const [totalsError, setTotalsError] = useState("");
  const [stats, setStats] = useState<InvoiceStats | null>(null);
  const [statsError, setStatsError] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<InvoiceDetail | null>(null);
  const [detailError, setDetailError] = useState("");
  const [generated, setGenerated] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const accounts = useInvoiceAccounts(query.version);
  const landing = useSearchLanding<MatchFilter>(query.matchStatus);
  const filters = distributionFilters(query);
  const summaryKey = JSON.stringify([filters.toString(), query.version]);

  function updateQuery(requested: Query) {
    // 重复点击同一条件时也重新读取，否则查询键不变，页面会停在加载状态
    const unchanged = JSON.stringify(requested) === JSON.stringify(query);
    const next = unchanged ? { ...requested, version: requested.version + 1 } : requested;
    setLoading(true);
    setError("");
    setSelected(null);
    setData(null);
    setMatching({});
    setNotice("");
    const filtersChanged = distributionFilters(next).toString() !== filters.toString();
    if (filtersChanged) {
      setTotals(null);
      setTotalsLoading(true);
      setStats(null);
    }
    if (next.version !== query.version || filtersChanged) {
      setTotalsError("");
      setStatsError("");
    }
    setQuery(next);
  }
  const refresh = () => updateQuery({ ...query, version: query.version + 1 });
  const detailRefresh = useDetailRefresh(data?.rows.map((row) => row.id) ?? [], refresh);
  function changeMatch(matchStatus: MatchFilter) {
    const params = new URLSearchParams(searchParams);
    if (matchStatus === "all") params.delete("match");
    else params.set("match", matchStatus);
    setSearchParams(params, { replace: true });
  }
  function changeQuery(next: Query) {
    detailRefresh.clearSelection();
    setGenerated(null);
    updateQuery(next);
  }

  useEffect(() => {
    // 浏览器返回缓存页时重新查询，避免显示过期的比对状态。
    function restore(event: PageTransitionEvent) {
      if (!event.persisted) return;
      setMatching({});
      setData(null);
      setLoading(true);
      setTotalsError("");
      setStatsError("");
      setQuery((current) => ({ ...current, version: current.version + 1 }));
    }
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, []);

  const paused = selected !== null || detailRefresh.blocked || detailRefresh.selected.length > 0;
  const live = useLiveQuery({
    queryKey: JSON.stringify(query),
    paused,
    read: (signal) => queryInvoiceMatchList<InvoiceListResult>(query, signal),
    receive: (response) => {
      setData(response.list);
      setMatching(Object.fromEntries(response.summaries.map((row) => [row.invoiceId, row])));
      setMatchCounts(response.counts);
      setNotice(response.notice);
      setLoading(false);
      setError("");
      const target = landing.settle(
        landsOnAll(query.matchStatus, "all", response.list.total, response.counts.all),
      );
      if (target) {
        changeMatch(target);
        changeQuery({ ...query, matchStatus: target, page: 1 });
      }
    },
    fail: (reason) => {
      setError(reason instanceof Error ? reason.message : "读取发票失败");
      setLoading(false);
    },
  });
  const totalLive = useLiveQuery({
    queryKey: summaryKey,
    paused,
    interval: 15000,
    read: (signal) => getInvoiceTotals(query, signal),
    receive: (response) => {
      setTotals(response);
      setTotalsError("");
      setTotalsLoading(false);
    },
    fail: (reason) => {
      setTotalsError(reason instanceof Error ? reason.message : "金额统计读取失败");
      setTotalsLoading(false);
    },
  });
  const statsLive = useLiveQuery({
    queryKey: summaryKey,
    paused,
    interval: 15000,
    read: (signal) => getInvoiceStats(filters, signal),
    receive: (response) => {
      setStats(response);
      setStatsError("");
    },
    fail: (reason) => setStatsError(reason instanceof Error ? reason.message : "发票分布读取失败"),
  });

  useEffect(() => {
    let active = true;
    if (selected) {
      getInvoice(selected).then(
        (value) => active && setDetail(value),
        (reason: unknown) =>
          active && setDetailError(reason instanceof Error ? reason.message : "读取明细失败"),
      );
    }
    return () => {
      active = false;
    };
  }, [selected]);

  const openMatching = (id: string) => navigate(matchingInvoicePath(id));
  return (
    <div className="invoice-list">
      <LiveRefreshNotice error={live.error || totalLive.error || statsLive.error} />
      <InvoiceSummary data={totals} loading={totalsLoading} error={totalsError} />
      <InvoiceCharts
        data={stats}
        loading={!stats && !statsError}
        error={statsError}
        accounts={accounts.items}
      />
      <Card className="invoice-list__panel" aria-labelledby="invoice-list-title">
        <CardHeader
          title={<span id="invoice-list-title">发票列表</span>}
          description={data ? `共 ${data.total} 张` : undefined}
        />
        <InvoiceFilters
          draft={draft}
          applied={query}
          accounts={accounts}
          loading={loading}
          onChange={setDraft}
          onSubmit={() => {
            const matchStatus = landing.submit(hasCriteria(draft));
            changeMatch(matchStatus);
            changeQuery({
              ...draft,
              matchStatus,
              page: 1,
              pageSize: query.pageSize,
              version: query.version + 1,
            });
          }}
          onReset={() => {
            landing.reset();
            setDraft(emptyFilters);
            changeMatch("all");
            changeQuery({
              ...emptyFilters,
              matchStatus: "all",
              page: 1,
              pageSize: query.pageSize,
              version: query.version + 1,
            });
          }}
          onRefresh={() => changeQuery({ ...query, version: query.version + 1 })}
          extraActions={
            <GenerateSelected
              ids={detailRefresh.selected}
              disabled={loading || detailRefresh.blocked}
              onDone={(invoices, created) => {
                detailRefresh.clearSelection();
                refresh();
                setGenerated({ tone: "success", text: generatedMessage(invoices, created) });
              }}
              onError={(text) => setGenerated({ tone: "danger", text })}
            />
          }
        />
        <div className="invoice-list__match">
          <Segmented
            label="按匹配状态筛选"
            value={query.matchStatus}
            disabled={loading}
            options={MATCH_OPTIONS.map(([value, label]) => ({ value, label, count: matchCounts?.[value] }))}
            onChange={(matchStatus) => {
              landing.reset();
              changeMatch(matchStatus);
              changeQuery({ ...query, matchStatus, page: 1 });
            }}
          />
          <span>概况卡与分布图按票面条件统计，不随匹配状态变化</span>
        </div>
        {landing.landed && !loading && (
          <SearchLandingNotice
            from={matchLabel(landing.landed.from)}
            to={matchLabel(landing.landed.to)}
            subject="发票"
          />
        )}
        {notice && <Alert tone="warning">{notice}</Alert>}
        {generated && <Alert tone={generated.tone}>{generated.text}</Alert>}
        <InvoiceDetailRefresh state={detailRefresh} />
        {error && <Alert tone="danger">{error}，可点击“刷新数据”重试。</Alert>}
        {totalsError && totalsError !== error && (
          <Alert tone="danger">{totalsError}，请点击“刷新数据”重试。</Alert>
        )}
        {loading && <Skeleton label="正在读取数据库发票" rows={2} />}
        {data && !loading && (
          <>
            {data.rows.length === 0 ? (
              <EmptyState
                title={
                  query.matchStatus === "all"
                    ? "当前条件下没有发票"
                    : `当前条件下没有「${matchLabel(query.matchStatus)}」的发票`
                }
                description={
                  query.matchStatus === "all"
                    ? "可调整筛选，或在“数据同步 → 柠檬云”导入发票。"
                    : "可切换匹配状态或调整其他筛选条件。"
                }
              />
            ) : (
              <InvoiceTable
                rows={data.rows}
                matching={matching}
                matchingError={error}
                refresh={detailRefresh}
                onMatch={openMatching}
                onDetail={(id) => {
                  setDetail(null);
                  setDetailError("");
                  setSelected(id);
                }}
              />
            )}
            <CardFooter>
              <Pagination
                label="发票分页"
                total={data.total}
                page={data.page}
                pageCount={Math.max(1, Math.ceil(data.total / data.pageSize))}
                pageSize={data.pageSize}
                pageSizes={[10, 20, 50, 100]}
                disabled={loading}
                onPageChange={(page) => changeQuery({ ...query, page })}
                onPageSizeChange={(pageSize) => changeQuery({ ...query, page: 1, pageSize })}
              />
            </CardFooter>
          </>
        )}
      </Card>
      {selected && (
        <InvoiceDetailDrawer
          detail={detail}
          error={detailError}
          summary={matching[selected]}
          onClose={() => setSelected(null)}
          onMatch={openMatching}
        />
      )}
    </div>
  );
}
