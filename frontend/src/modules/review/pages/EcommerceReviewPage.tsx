import { useState } from "react";
import { useSearchParams } from "react-router";
import {
  Badge,
  Button,
  Card,
  CardFooter,
  CardHeader,
  DataTable,
  EmptyState,
  ErrorState,
  LiveRefreshNotice,
  Pagination,
  Segmented,
  Skeleton,
  StatCard,
  StatGrid,
  type Column,
} from "../../../shared/components/ui";
import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { EcommerceReviewDetails } from "../components/EcommerceReviewDetails";
import { FinanceIcon } from "../components/FinanceIcon";
import { FinanceSearchForm } from "../components/FinanceSearchForm";
import { ReviewListToolbar } from "../components/ReviewListToolbar";
import {
  queryEcommerceReview,
  type ContractButton,
  type EcommerceReviewQuery,
  type EcommerceReviewResult,
  type EcommerceReviewStatus,
  type EcommerceReviewSummary,
} from "../ecommerce-review-api";
import "../components/review.css";

const STATUSES = [
  { key: "all", label: "全部报关单", glyph: "报" },
  { key: "generated", label: "已生成子采购", glyph: "采" },
  { key: "pending", label: "未生成子采购", glyph: "待" },
] as const;

type State =
  | { kind: "loading" }
  | { kind: "ready"; data: EcommerceReviewResult }
  | { kind: "error"; message: string };

export function EcommerceReviewPage({ contractButton }: { contractButton?: ContractButton }) {
  const [params] = useSearchParams();
  const [query, setQuery] = useState<EcommerceReviewQuery>({
    supplierName: params.get("supplierName") || "",
    declarantName: params.get("declarantName") || "",
    documentNo: params.get("documentNo") || "",
    purchaseOrderNo: params.get("purchaseOrderNo") || "",
    createdFrom: "",
    createdTo: "",
    status: "all",
    page: 1,
    pageSize: 20,
  });
  const [state, setState] = useState<State>({ kind: "loading" });
  const [counts, setCounts] = useState<EcommerceReviewResult["counts"]>();
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set());
  const [reload, setReload] = useState(0);
  const live = useLiveQuery({
    queryKey: JSON.stringify([query, reload]),
    read: (signal) => queryEcommerceReview(query, signal),
    start: () => setState({ kind: "loading" }),
    receive: (data) => {
      setState({ kind: "ready", data });
      setCounts(data.counts);
    },
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "查询失败，请稍后重试" }),
  });

  function change(patch: Partial<EcommerceReviewQuery>) {
    setExpanded(new Set());
    setQuery((current) => ({ ...current, page: 1, ...patch }));
  }
  const refresh = () => setReload((version) => version + 1);
  const select = (status: EcommerceReviewStatus) => change({ status });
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
          onClick={() =>
            setExpanded((current) => {
              const next = new Set(current);
              if (next.has(row.id)) next.delete(row.id);
              else next.add(row.id);
              return next;
            })
          }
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
      key: "status",
      header: "子采购状态",
      render: (row) =>
        row.orderCount ? <Badge tone="success">已生成</Badge> : <Badge tone="neutral">未生成</Badge>,
    },
  ];

  return (
    <div className="fr-page">
      <LiveRefreshNotice error={live.error} />
      {counts && (
        <StatGrid label="电商核对概况">
          {STATUSES.map(({ key, label, glyph }) => (
            <StatCard
              key={key}
              glyph={glyph}
              label={label}
              value={`${counts[key]} 张`}
              tone={key === "all" ? "primary" : key === "generated" ? "success" : "neutral"}
              selected={query.status === key}
              disabled={busy}
              onSelect={() => select(key)}
            />
          ))}
        </StatGrid>
      )}
      <Card className="fr-panel">
        <CardHeader
          title="电商报关单"
          actions={
            <Segmented
              label="按子采购状态筛选"
              options={STATUSES.map(({ key, label }) => ({ value: key, label, count: counts?.[key] }))}
              value={query.status}
              onChange={select}
              disabled={busy}
            />
          }
        />
        <FinanceSearchForm
          source="logistics"
          initial={{
            supplierName: query.supplierName,
            declarantName: query.declarantName,
            documentNo: query.documentNo,
            purchaseOrderNo: query.purchaseOrderNo,
            createdFrom: query.createdFrom,
            createdTo: query.createdTo,
          }}
          busy={busy}
          onSearch={change}
        />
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
                columns={columns}
                rows={state.data.items}
                rowKey={(row) => row.id}
                rowTone={(row) => (expanded.has(row.id) ? "accent" : undefined)}
                renderDetails={(row) =>
                  expanded.has(row.id) ? (
                    <div id={`ecommerce-declaration-${row.id}`}>
                      <EcommerceReviewDetails
                        key={`${row.sourceVersion}:${row.purchaseLineCount}`}
                        id={row.id}
                        contractButton={contractButton}
                      />
                    </div>
                  ) : null
                }
                minWidth={850}
              />
            ) : (
              <EmptyState title="没有符合条件的电商报关单" description="请调整查询条件或切换子采购状态。" />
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
