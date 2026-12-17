import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { LiveRefreshNotice } from "../../../shared/components/ui";
import type { CurrencyEvidence } from "../types";
import { useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { Card, CardFooter, CardHeader, Pagination, Segmented } from "../../../shared/components/ui";
import { approveDeclaration, approveDeclarations, queryDeclarations } from "../api";
import type { ReviewLinks } from "../approval-progress";
import { BatchApproveDialog } from "../components/BatchApproveDialog";
import { FinanceSearchForm } from "../components/FinanceSearchForm";
import { FinanceComparison } from "../components/FinanceComparison";
import { ReviewDialog } from "../components/ReviewDialog";
import { ReviewStats } from "../components/ReviewStats";
import type {
  BatchApproveResult,
  ComparisonGroup,
  ComparisonResult,
  ComparisonState,
  DeclarationListQuery,
  ReviewFilter,
} from "../types";

// 状态切换只列三种基本状态；异常分类、可自动审核由上方概况卡进入
const FILTERS = ["all", "pending", "approved"] as const;
const FILTER_LABELS: Record<(typeof FILTERS)[number], string> = {
  all: "全部报关单",
  pending: "待审核",
  approved: "审核通过",
};

export function ReviewPage({ links }: { links?: ReviewLinks }) {
  const [searchParams] = useSearchParams();
  const exactDeclarationNo = searchParams.get("exactDeclarationNo") || "";
  const [state, setState] = useState<ComparisonState>({ kind: "loading" });
  const [query, setQuery] = useState<DeclarationListQuery>({
    keyword: "",
    supplierId: "",
    supplierName: searchParams.get("supplierName") || "",
    declarantName: searchParams.get("declarantName") || "",
    documentNo:
      exactDeclarationNo ||
      searchParams.get("documentNo") ||
      [searchParams.get("recordNo"), searchParams.get("declarationNo"), searchParams.get("keyword")]
        .filter(Boolean)
        .join(","),
    exactDeclarationNo,
    purchaseOrderNo: searchParams.get("purchaseOrderNo") || "",
    createdFrom: searchParams.get("createdFrom") || "",
    createdTo: searchParams.get("createdTo") || "",
    // 工作台"待审批"分区跳转时带 status=pending
    status: searchParams.get("status") === "pending" ? "pending" : "all",
    page: 1,
    pageSize: 20,
  });
  const [refresh, setRefresh] = useState(0);
  // 每次加载成功递增，用于重置列表的展开状态。
  const [loads, setLoads] = useState(0);
  // 最近一次成功结果的计数；重新查询时保留，概况卡与状态切换不闪烁
  const [counts, setCounts] = useState<ComparisonResult["counts"] | null>(null);
  const [review, setReview] = useState<ComparisonGroup | null>(null);
  const [reviewNeedsDetails, setReviewNeedsDetails] = useState(false);
  const [batch, setBatch] = useState<ComparisonGroup[] | null>(null);
  const [batchResult, setBatchResult] = useState<BatchApproveResult | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [approvalError, setApprovalError] = useState("");
  const submitLock = useRef(false);
  const live = useLiveQuery({
    start: () => setState({ kind: "loading" }),
    queryKey: JSON.stringify([query, refresh]),
    paused: submitting || review !== null || batch !== null,
    read: (signal) => queryDeclarations({ ...query, includeDetails: false }, signal),
    receive: (result, background) => {
      setState({ kind: "ready", result });
      if (!background) setLoads((value) => value + 1);
      setCounts(result.counts);
    },
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "加载失败，请稍后重试" }),
  });

  async function approve(note: string, evidence: CurrencyEvidence[]) {
    if (!review || submitLock.current) return;
    submitLock.current = true;
    setSubmitting(true);
    setApprovalError("");
    try {
      await approveDeclaration(review.id, review.contentSha256, note, evidence);
      setReview(null);
      setRefresh((value) => value + 1);
    } catch (error) {
      setApprovalError(error instanceof Error ? error.message : "审核失败，请核实后重试");
    } finally {
      submitLock.current = false;
      setSubmitting(false);
    }
  }
  async function approveBatch(note: string) {
    if (!batch || submitLock.current) return;
    submitLock.current = true;
    setSubmitting(true);
    setApprovalError("");
    try {
      const result = await approveDeclarations(batch, note);
      setBatchResult(result);
      if (!result.skipped.length && result.approved.length === batch.length) setBatch(null);
    } catch (error) {
      setApprovalError(error instanceof Error ? error.message : "批量审核失败，请刷新后查看结果");
    } finally {
      // 无论结果如何都重新读取：跳过的报关单可能已有新内容，失败时也可能部分已保存
      setRefresh((value) => value + 1);
      submitLock.current = false;
      setSubmitting(false);
    }
  }
  const busy = state.kind === "loading" || submitting;
  return (
    <div className="fr-page">
      <LiveRefreshNotice error={live.error} />
      {counts && (
        <ReviewStats
          counts={counts}
          value={query.status}
          onSelect={(status) => setQuery((current) => ({ ...current, status, page: 1 }))}
        />
      )}
      <Card className="fr-panel">
        <CardHeader
          title={
            query.status === "margin_alert"
              ? "报关单 · 申报幅度异常"
              : query.status === "unit_mismatch"
                ? "报关单 · 单位不一致"
                : query.status === "auto"
                  ? "报关单 · 可自动审核通过"
                  : query.status === "customs_approved"
                    ? "报关单 · 海关审核通过"
                    : query.status === "approved_this_month"
                      ? "报关单 · 本月审核通过"
                      : "报关单"
          }
          actions={
            <Segmented
              label="按审核状态筛选"
              value={query.status}
              disabled={busy}
              options={FILTERS.map((key) => ({
                value: key,
                label: FILTER_LABELS[key],
                count: counts?.[key],
              }))}
              onChange={(status: ReviewFilter) => setQuery((current) => ({ ...current, status, page: 1 }))}
            />
          }
        />
        <FinanceSearchForm
          initial={{
            supplierName: query.supplierName || "",
            declarantName: query.declarantName || "",
            documentNo: query.documentNo || "",
            purchaseOrderNo: query.purchaseOrderNo || "",
            createdFrom: query.createdFrom || "",
            createdTo: query.createdTo || "",
          }}
          busy={busy}
          onSearch={(criteria) => {
            setQuery((current) => ({
              ...current,
              ...criteria,
              keyword: "",
              supplierId: "",
              page: 1,
              exactDeclarationNo:
                criteria.documentNo === current.exactDeclarationNo ? current.exactDeclarationNo : "",
            }));
          }}
        />
        <FinanceComparison
          key={state.kind === "ready" ? `ready-${loads}` : state.kind}
          state={state}
          links={links}
          initialExpanded={
            query.exactDeclarationNo && state.kind === "ready"
              ? state.result.groups.map((group) => group.id)
              : undefined
          }
          busy={busy}
          lazyDetails
          onReview={(group, needsDetails) => {
            setApprovalError("");
            setReviewNeedsDetails(Boolean(needsDetails));
            setReview(group);
          }}
          onBatchApprove={(groups) => {
            setApprovalError("");
            setBatchResult(null);
            setBatch(groups);
          }}
          onRetry={() => setRefresh((value) => value + 1)}
          pagination={
            state.kind === "ready" && (
              <CardFooter>
                <Pagination
                  label="报关单分页"
                  total={state.result.total ?? 0}
                  page={state.result.page ?? query.page}
                  pageCount={state.result.pages ?? 1}
                  pageSize={state.result.pageSize ?? query.pageSize}
                  pageSizes={[10, 20, 50]}
                  disabled={submitting}
                  onPageChange={(page) => setQuery((current) => ({ ...current, page }))}
                  onPageSizeChange={(pageSize) => setQuery((current) => ({ ...current, page: 1, pageSize }))}
                />
              </CardFooter>
            )
          }
        />
      </Card>
      {review && (
        <ReviewDialog
          key={`${review.id}-${review.contentSha256}`}
          group={review}
          needsDetails={reviewNeedsDetails}
          links={links}
          busy={submitting}
          error={approvalError}
          onClose={() => {
            if (!submitting) setReview(null);
          }}
          onApprove={(note, evidence) => void approve(note, evidence)}
        />
      )}
      {batch && (
        <BatchApproveDialog
          groups={batch}
          busy={submitting}
          error={approvalError}
          result={batchResult}
          onClose={() => {
            if (!submitting) setBatch(null);
          }}
          onApprove={(note) => void approveBatch(note)}
        />
      )}
    </div>
  );
}
