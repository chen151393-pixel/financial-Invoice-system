import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  CardFooter,
  EmptyState,
  ErrorState,
  Field,
  FilterBar,
  Icon,
  Pagination,
  Skeleton,
  StatCard,
  StatGrid,
  Tabs,
} from "../../../shared/components/ui";
import { CustomsDemoImport } from "./CustomsDemoImport";
import { CustomsDemoReview } from "./CustomsDemoDetail";
import { CustomsDemoTable } from "./CustomsDemoTable";
import { demoCompanies, queryCustomsDemo } from "./customs-demo-data";
import type {
  BusinessLine,
  CustomsDemoQuery,
  CustomsDemoRecord,
  DemoFilter,
  DemoState,
} from "./customs-demo-types";
import "./customs-workspace-demo.css";

const filterOptions: readonly { key: DemoFilter; label: string }[] = [
  { key: "all", label: "全部" },
  { key: "matched", label: "一致" },
  { key: "different", label: "有差异" },
  { key: "waiting_receipt", label: "待海关回传" },
  { key: "waiting_source", label: "待来源" },
  { key: "approved", label: "已审核" },
];
const stateOptions: readonly { key: DemoState; label: string }[] = [
  { key: "ready", label: "正常数据" },
  { key: "loading", label: "加载中" },
  { key: "empty", label: "空结果" },
  { key: "error", label: "请求失败" },
];

/** 独立页面示例：只读取本目录固定样例，不导入正式业务 API。 */
export function CustomsWorkspaceDemoPage({
  businessLine,
  initialState = "ready",
}: {
  businessLine: BusinessLine;
  initialState?: DemoState;
}) {
  const [query, setQuery] = useState<CustomsDemoQuery>({
    businessLine,
    keyword: "",
    company: "",
    status: "all",
    page: 1,
    pageSize: 5,
  });
  const [keyword, setKeyword] = useState("");
  const [company, setCompany] = useState("");
  const [previewState, setPreviewState] = useState<DemoState>(initialState);
  const [expanded, setExpanded] = useState<string[]>(businessLine === "ecommerce" ? ["ec-1"] : []);
  const [review, setReview] = useState<CustomsDemoRecord | null>(null);
  const [importing, setImporting] = useState(false);
  const result = queryCustomsDemo(query);
  const sourceLabel = businessLine === "ecommerce" ? "电商来源" : "NS 来源";

  function filter(status: DemoFilter) {
    setQuery((current) => ({ ...current, status, page: 1 }));
    setExpanded([]);
  }
  function reset() {
    setKeyword("");
    setCompany("");
    setQuery({ businessLine, keyword: "", company: "", status: "all", page: 1, pageSize: 5 });
    setExpanded([]);
    setPreviewState("ready");
  }

  return (
    <div className="customs-demo">
      <div className="customs-demo__scope">
        <span>
          <Icon name="contract" />
          {sourceLabel}报关数据 <Icon name="chevronRight" />
          真实海关回传比对
        </span>
        <Badge tone="info" dot={false}>
          {businessLine === "ecommerce" ? "仅核对报关数据" : "外贸海关比对示例"}
        </Badge>
      </div>
      {previewState === "loading" && <Skeleton label="演示：正在读取概况" rows={1} />}
      {previewState === "ready" && (
        <StatGrid label="当前查询范围的样例概况" min={160}>
          <StatCard
            glyph="单"
            label="报关单总数"
            value={result.counts.all}
            note="当前抬头与关键词范围"
            tone="primary"
            compact
            selected={query.status === "all"}
            onSelect={() => filter("all")}
          />
          <StatCard
            glyph="差"
            label="有差异"
            value={result.counts.different}
            note="核实数量、单位或总价"
            tone="warning"
            compact
            selected={query.status === "different"}
            onSelect={() => filter("different")}
          />
          <StatCard
            glyph="待"
            label="待海关回传"
            value={result.counts.waiting_receipt}
            note="来源已到，等待回传"
            tone="info"
            compact
            selected={query.status === "waiting_receipt"}
            onSelect={() => filter("waiting_receipt")}
          />
          <StatCard
            glyph="审"
            label="已审核"
            value={result.counts.approved}
            note="预置海关审核记录"
            tone="success"
            compact
            selected={query.status === "approved"}
            onSelect={() => filter("approved")}
          />
        </StatGrid>
      )}
      <Card>
        <CardHeader
          title="报关数据与海关回传"
          description="先看比对结论，展开报关单查看两侧明细；全部数字均为样例。"
          actions={
            <div className="customs-demo__actions">
              <Button disabled title="报关拉取接口尚未接入此示例">
                <Icon name="refresh" />
                拉取报关数据（未接入）
              </Button>
              <Button variant="primary" onClick={() => setImporting(true)}>
                <Icon name="download" />
                海关回传导入示例
              </Button>
            </div>
          }
        />
        <FilterBar
          embedded
          onSubmit={() => {
            setQuery((current) => ({ ...current, keyword: keyword.trim(), company, page: 1 }));
            setExpanded([]);
          }}
          pending={
            keyword.trim() !== query.keyword || company !== query.company
              ? "条件已修改，点击查询样例后生效"
              : undefined
          }
          actions={
            <>
              <Button type="submit" variant="primary">
                查询样例
              </Button>
              <Button onClick={reset}>重置</Button>
            </>
          }
        >
          <Field label="申报抬头">
            <select value={company} onChange={(event) => setCompany(event.target.value)}>
              <option value="">全部抬头</option>
              {demoCompanies.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </Field>
          <Field label="报关单号 / 来源单号 / 收货人" grow>
            <input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="例如：0081 或 NORTH BAY"
            />
          </Field>
        </FilterBar>
        <div className="customs-demo__tabs">
          <Tabs
            label="比对状态筛选"
            value={query.status}
            items={filterOptions.map((item) => ({
              ...item,
              count: previewState === "ready" ? result.counts[item.key] : undefined,
            }))}
            onChange={filter}
          />
        </div>
        {previewState === "loading" && <Skeleton label="演示：正在读取报关数据" rows={5} />}
        {previewState === "error" && (
          <ErrorState
            title="暂时无法读取报关数据（演示）"
            message="查询条件已保留，可恢复正常样例继续查看。"
            action={<Button onClick={() => setPreviewState("ready")}>恢复正常样例</Button>}
          />
        )}
        {previewState === "empty" && (
          <EmptyState
            title="当前范围暂无报关数据（演示）"
            description="拉取来源或导入海关回传后，将在这里展示比对记录。"
            action={<Button onClick={reset}>恢复全部样例</Button>}
          />
        )}
        {previewState === "ready" && (
          <>
            <CustomsDemoTable
              rows={result.items}
              expanded={expanded}
              onExpand={(id) =>
                setExpanded((current) =>
                  current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
                )
              }
              onReview={setReview}
              onReset={reset}
            />
            <Pagination
              label="报关样例分页"
              total={result.total}
              unit="张"
              page={result.page}
              pageCount={result.pages}
              pageSize={query.pageSize}
              pageSizes={[5, 10]}
              onPageChange={(page) => {
                setQuery((current) => ({ ...current, page }));
                setExpanded([]);
              }}
              onPageSizeChange={(pageSize) => {
                setQuery((current) => ({ ...current, pageSize, page: 1 }));
                setExpanded([]);
              }}
            />
          </>
        )}
        <CardFooter>
          <span className="customs-demo__muted">一致与已审核可重叠；海关审核仅确认当前两侧报关版本。</span>
        </CardFooter>
      </Card>
      {businessLine === "ecommerce" && (
        <Alert tone="info">
          电商海关审核独立于开票跟进、应收统计和 NS 回写；这些后续功能需另行明确业务依据。
        </Alert>
      )}
      <details className="customs-demo__state-preview">
        <summary>查看加载、空结果和失败状态</summary>
        <Tabs label="演示页面状态" value={previewState} items={stateOptions} onChange={setPreviewState} />
      </details>
      {review && <CustomsDemoReview record={review} onClose={() => setReview(null)} />}
      {importing && <CustomsDemoImport onClose={() => setImporting(false)} />}
    </div>
  );
}
