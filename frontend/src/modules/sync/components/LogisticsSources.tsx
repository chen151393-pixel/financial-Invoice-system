import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  Dialog,
  EmptyState,
  ErrorState,
  Field,
  FilterBar,
  Pagination,
  Skeleton,
  type Column,
} from "../../../shared/components/ui";
import {
  logisticsSourceDetail,
  logisticsSources,
  type LogisticsSnapshot,
  type LogisticsSource,
} from "../api/logistics-api";
import { useLogisticsQuery } from "../hooks/useLogisticsQuery";
import { syncTime } from "../types/background";

const checkLabels = {
  missing: "完整扫描未返回，已标记失效",
  restored: "同版资料重新出现",
  refreshed: "同版资料内容有变化",
};

const lineColumns: Column<LogisticsSnapshot["rows"][number]>[] = [
  { key: "sequence", header: "实际项号", render: (row) => row.sequence ?? "—" },
  { key: "hs", header: "商品编号", render: (row) => row.hsCode ?? "—" },
  { key: "name", header: "商品及规格原文", render: (row) => row.declarationName ?? "—" },
  {
    key: "quantity",
    header: "数量 / 单位",
    render: (row) => `${row.quantity ?? "—"} / ${row.declarationUnit ?? "—"}`,
  },
  { key: "price", header: "单价", align: "right", render: (row) => row.unitPrice ?? "—" },
  {
    key: "amount",
    header: "回传总金额 / 币种",
    align: "right",
    render: (row) => `${row.totalAmount ?? "—"} / ${row.currency ?? "—"}`,
  },
];

export function LogisticsVersionInfo({ snapshot }: { snapshot: LogisticsSnapshot }) {
  return (
    <p>
      最终版次：{snapshot.versionNo ?? "旧协议未提供"} · 确认时间：{syncTime(snapshot.confirmedAt ?? null)} ·
      发布时间：{syncTime(snapshot.publishedAt ?? null)}
    </p>
  );
}

function SourceDetail({ id, close }: { id: number; close: () => void }) {
  const { data, error, refresh } = useLogisticsQuery(`logistics-detail:${id}`, (signal) =>
    logisticsSourceDetail(id, signal),
  );
  const [revision, setRevision] = useState<number | null>(null);
  const snapshot =
    revision === null
      ? data?.declaration.snapshot
      : data?.history.find((version) => version.revision === revision)?.snapshot;
  return (
    <Dialog title="物流回传来源与观察版本" onClose={close} className="sync-logistics__detail">
      <CardContent>
        {error && (
          <ErrorState title="资料读取失败" message={error} action={<Button onClick={refresh}>重试</Button>} />
        )}
        {!data && !error && <Skeleton label="正在读取物流资料" />}
        {data && (
          <>
            <p>
              {data.declaration.declaration_no} · {data.declaration.container_no} ·{" "}
              {data.declaration.customs_title}
            </p>
            {data.declaration.review_required && (
              <Alert tone="warning" title="来源待人工复核">
                {data.declaration.review_reason}
              </Alert>
            )}
            {!!data.checks?.length && (
              <details>
                <summary>复核记录（{data.checks.length}）</summary>
                <ul>
                  {data.checks.map((check) => (
                    <li key={check.id}>
                      {syncTime(check.created_at)} · {checkLabels[check.kind]}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <Field label="查看观察版本">
              <select
                value={revision ?? ""}
                onChange={(event) =>
                  setRevision(event.target.value === "" ? null : Number(event.target.value))
                }
              >
                <option value="">当前快照</option>
                {data.history.map((version) => (
                  <option key={version.revision} value={version.revision}>
                    第 {version.revision} 版 · {version.is_active ? "有效资料" : "资料未返回"} ·{" "}
                    {version.version_id}
                  </option>
                ))}
              </select>
            </Field>
            {snapshot && <LogisticsVersionInfo snapshot={snapshot} />}
            {snapshot && (
              <DataTable
                label="物流回传原始明细"
                columns={lineColumns}
                rows={snapshot.rows.map((row, index) => ({ ...row, key: String(index) }))}
                rowKey={(row) => row.key}
                minWidth={900}
              />
            )}
            <small className="sync-muted">金额为回传原币金额，不重算总价；仅保留本地实际观察到的版本。</small>
          </>
        )}
      </CardContent>
    </Dialog>
  );
}

export function LogisticsSources() {
  const [input, setInput] = useState("");
  const [container, setContainer] = useState("");
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<number | null>(null);
  const { data, error, refresh } = useLogisticsQuery(
    `logistics-sources:${page}:${container}`,
    (signal) => logisticsSources(page, container, signal),
    detail !== null,
  );
  const columns: Column<LogisticsSource>[] = [
    {
      key: "number",
      header: "报关号 / 货柜号",
      render: (row) => (
        <>
          {row.declaration_no}
          <small>{row.container_no}</small>
        </>
      ),
    },
    { key: "title", header: "资料抬头", render: (row) => row.customs_title },
    {
      key: "times",
      header: "确认 / 发布时间",
      render: (row) => (
        <>
          {syncTime(row.confirmed_at)}
          <small>{syncTime(row.published_at)}</small>
        </>
      ),
    },
    {
      key: "version",
      header: "资料 ID / 最终版本",
      render: (row) => (
        <>
          {row.external_id}
          <small>{row.version_id}</small>
          <small>
            {row.protocol === "customs-final-v2"
              ? `最终版次 ${row.version_no ?? "—"}`
              : "旧回传历史，待人工映射"}
          </small>
        </>
      ),
    },
    {
      key: "state",
      header: "当前状态",
      render: (row) => (
        <>
          <Badge tone={row.is_active ? "neutral" : "warning"}>
            {row.protocol === "returns-v1" ? "旧回传历史" : row.is_active ? "当前有效" : "当前未返回"}
          </Badge>
          {row.review_required && <small>待人工复核：{row.review_reason}</small>}
        </>
      ),
    },
    {
      key: "action",
      header: "操作",
      render: (row) => (
        <Button size="sm" onClick={() => setDetail(row.id)}>
          查看明细与版本
        </Button>
      ),
    },
  ];
  return (
    <Card>
      <CardHeader
        title="已保存的物流来源"
        description="按资料 ID 保存，不将多抬头分组自动合并为整张报关单"
        actions={<Button onClick={refresh}>刷新资料</Button>}
      />
      <FilterBar
        embedded
        onSubmit={() => {
          setContainer(input);
          setPage(1);
          refresh();
        }}
        actions={
          <Button type="submit" variant="primary">
            查询
          </Button>
        }
      >
        <Field label="货柜号">
          <input value={input} onChange={(event) => setInput(event.target.value)} />
        </Field>
      </FilterBar>
      <CardContent>
        {error && (
          <ErrorState
            title="来源资料读取失败"
            message={error}
            action={<Button onClick={refresh}>重试</Button>}
          />
        )}
        {!data && !error && <Skeleton label="正在读取物流来源" />}
        {data && (
          <>
            <DataTable
              label="物流来源资料"
              columns={columns}
              rows={data.items}
              rowKey={(row) => String(row.id)}
              minWidth={960}
            />
            {!data.items.length && (
              <EmptyState
                title="当前范围没有已保存的物流资料"
                description="完整拉取成功后显示来源；请在上方查看真实执行状态。"
              />
            )}
            <Pagination
              label="物流来源分页"
              total={data.total}
              page={data.page}
              pageCount={data.pages}
              pageSize={data.pageSize}
              pageSizes={[20]}
              onPageChange={setPage}
              onPageSizeChange={() => {}}
            />
          </>
        )}
      </CardContent>
      {detail !== null && <SourceDetail id={detail} close={() => setDetail(null)} />}
    </Card>
  );
}
