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
  { key: "range", header: "柜号范围", render: (row) => row.containerNo || "当前全部 BR 资料" },
  {
    key: "phase",
    header: "状态",
    render: (row) => (
      <>
        <Badge tone={row.phase === "completed" ? "success" : row.phase === "failed" ? "danger" : "neutral"}>
          {row.statusLabel}
        </Badge>
        <small>{row.error}</small>
      </>
    ),
  },
  { key: "read", header: "读取资料 / 页数", align: "right", render: (row) => `${row.read} / ${row.pages}` },
  {
    key: "saved",
    header: "新增 / 更正或恢复 / 消失",
    align: "right",
    render: (row) =>
      row.result ? `${row.result.created} / ${row.result.updated} / ${row.result.missing}` : "—",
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
              minWidth={960}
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
