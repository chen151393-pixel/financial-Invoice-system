import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  DataTable,
  EmptyState,
  ErrorState,
  Pagination,
  Skeleton,
  type Column,
} from "../../../shared/components/ui";
import { logisticsJobs, type LogisticsJob } from "../api/logistics-api";
import { useLogisticsQuery } from "../hooks/useLogisticsQuery";
import { syncTime } from "../types/background";
import { LogisticsInvoicingIssues } from "./LogisticsInvoicingIssues";

const columns: Column<LogisticsJob>[] = [
  {
    key: "time",
    width: "18%",
    header: "执行时间 / 触发方式",
    render: (row) => (
      <>
        {syncTime(row.createdAt)}
        <small>
          {row.triggerLabel} · {row.requestId} · {row.protocolLabel}
        </small>
      </>
    ),
  },
  {
    key: "range",
    width: "13%",
    header: "查询范围",
    render: (row) => (
      <>
        {row.containerNo || "全部货柜"}
        <small>{row.startDate && row.endDate ? `实际装柜 ${row.startDate} 至 ${row.endDate}` : "不限实际装柜日期"}</small>
      </>
    ),
  },
  {
    key: "phase",
    width: "13%",
    header: "状态",
    render: (row) => (
      <>
        <Badge tone={row.result?.invoicingFailed ? "warning" : row.phase === "completed" ? "success" : row.phase === "failed" ? "danger" : "neutral"}>
          {row.statusLabel}
        </Badge>
        <small>{row.error}</small>
      </>
    ),
  },
  { key: "read", header: "读取 / 页数", width: "8%", align: "right", render: (row) => `${row.read} / ${row.pages}` },
  {
    key: "saved",
    header: "新增 / 更新 / 失效 / 开票资料失败",
    width: "21%",
    align: "right",
    render: ({ result }) =>
      result ? (
        <>
          {result.created} / {result.updated} / {result.missing} / {result.invoicingFailed ?? 0}
          {!!result.unchanged && <small>已存在，内容未变更 {result.unchanged} 份</small>}
        </>
      ) : (
        "—"
      ),
  },
  {
    key: "issues",
    header: "开票资料问题",
    render: (row) =>
      row.result?.invoicingFailed ? (
        <LogisticsInvoicingIssues requestId={row.requestId} count={row.result.invoicingFailed} />
      ) : (
        "—"
      ),
  },
];

export function LogisticsSyncRecords() {
  const [page, setPage] = useState(1);
  const { data, error, refresh } = useLogisticsQuery(`logistics-jobs:${page}`, (signal) =>
    logisticsJobs(page, signal),
  );
  return (
    <Card role="region" aria-label="物流系统同步执行记录">
      <CardHeader
        title="物流系统同步执行记录"
        description="手动与定时统一记录 · 北京时间"
        actions={<Button onClick={refresh}>刷新记录</Button>}
      />
      <CardContent>
        {error &&
          (data ? (
            <Alert tone="danger" title="刷新失败">
              {error}
            </Alert>
          ) : (
            <ErrorState
              title="执行记录读取失败"
              message={error}
              action={<Button onClick={refresh}>重试</Button>}
            />
          ))}
        {!data && !error && <Skeleton label="正在读取物流执行记录" />}
        {data && (
          <>
            <DataTable
              label="物流系统执行记录表"
              columns={columns}
              rows={data.items}
              rowKey={(row) => row.requestId}
              minWidth={1100}
            />
            {data.items.length === 0 && (
              <EmptyState
                title="物流系统暂无执行记录"
                description="提交手动拉取或启用定时计划后，真实作业记录会在此显示。"
              />
            )}
            <Pagination
              label="物流执行记录分页"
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
    </Card>
  );
}
