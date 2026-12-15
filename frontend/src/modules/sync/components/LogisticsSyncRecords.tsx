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

const columns: Column<LogisticsJob>[] = [
  {
    key: "time",
    width: "21%",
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
    width: "15%",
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
    width: "17%",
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
  { key: "read", header: "读取 / 页数", width: "11%", align: "right", render: (row) => `${row.read} / ${row.pages}` },
  {
    key: "saved",
    header: "新增 / 更新 / 失效 / 开票资料失败",
    width: "21%",
    align: "right",
    render: (row) =>
      row.result ? `${row.result.created} / ${row.result.updated} / ${row.result.missing} / ${row.result.invoicingFailed ?? 0}` : "—",
  },
  {
    key: "issues",
    header: "失败原因和缺失子字段",
    render: (row) => row.result?.invoicingIssues?.length ? (
      <details className="sync-logistics__issues">
        <summary>查看 {row.result.invoicingFailed} 份开票资料问题</summary>
        <ul>
          {row.result.invoicingIssues.map((issue, index) => (
            <li key={`${issue.declarationNo}:${issue.customsTitle}:${index}`}>
              <strong>第 {issue.pageNo} 页 · {issue.declarationNo} · {issue.customsTitle}</strong>
              <span>柜号 {issue.containerNo}；已保存来源快照，开票任务未放行。</span>
              <ul>{issue.fields.map((field, fieldIndex) => <li key={`${field}:${fieldIndex}`}>{field}</li>)}</ul>
              {issue.omittedFields > 0 && <span>另有 {issue.omittedFields} 个字段问题未在此展开。</span>}
            </li>
          ))}
        </ul>
        {(row.result.omittedDeclarations ?? 0) > 0 && <p>另有 {row.result.omittedDeclarations} 份资料未在此展开。</p>}
      </details>
    ) : "—",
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
