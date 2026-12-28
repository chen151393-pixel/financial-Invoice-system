import { useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardFooter,
  CardHeader,
  EmptyState,
  ErrorState,
  LiveRefreshNotice,
  Pagination,
  Segmented,
  Skeleton,
} from "../../../shared/components/ui";
import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { getInvoiceArchives, retryInvoiceArchive } from "../api/invoice-archive-api";
import { InvoiceArchiveTable } from "../components/InvoiceArchiveTable";
import type {
  ArchiveState,
  InvoiceArchiveList,
  InvoiceArchiveQuery,
  InvoiceArchiveRow,
} from "../types/invoice-archive";
import "./matching.css";
import "./matching-parts.css";

type Remote =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: InvoiceArchiveList };

const STATES: { value: ArchiveState; label: string; help: string; empty: string }[] = [
  {
    value: "failed",
    label: "归档失败",
    help: "票号不符、没有附件等问题重试也不会成功。请先核实处理，再点“重新归档”；也可在开票任务详情手动上传。",
    empty: "没有归档失败的发票",
  },
  {
    value: "retrying",
    label: "等待重试",
    help: "柠檬云或共享盘等连接类故障，系统每小时自动重试，直到成功。恢复后可点“重新归档”立即处理。",
    empty: "没有等待重试的发票",
  },
  {
    value: "waiting",
    label: "排队中",
    help: "比对已通过，等待后台下载并归档。",
    empty: "没有排队中的发票",
  },
];

/** 仅系统管理员可用，权限由后端校验；这里只调整队列，不直接下载或写共享盘。 */
export function InvoiceArchivePage() {
  const [query, setQuery] = useState<InvoiceArchiveQuery>({ state: "failed", page: 1, pageSize: 20 });
  const [refresh, setRefresh] = useState(0);
  const [state, setState] = useState<Remote>({ kind: "loading" });
  const [retrying, setRetrying] = useState("");
  const [feedback, setFeedback] = useState<{ error: boolean; text: string } | null>(null);
  const live = useLiveQuery({
    queryKey: JSON.stringify([query, refresh]),
    paused: retrying !== "",
    read: (signal) => getInvoiceArchives(query, signal),
    receive: (data) => {
      // 处理完最后一页的记录后回到仍有数据的页码。
      if (data.page > data.pages) change({ page: data.pages });
      else setState({ kind: "ready", data });
    },
    fail: (error) =>
      setState({ kind: "error", message: error instanceof Error ? error.message : "归档任务读取失败" }),
  });

  function change(patch: Partial<InvoiceArchiveQuery>) {
    setState({ kind: "loading" });
    setQuery((current) => ({ ...current, page: 1, ...patch }));
  }
  function reload() {
    setState({ kind: "loading" });
    setRefresh((value) => value + 1);
  }
  async function retry(row: InvoiceArchiveRow) {
    if (retrying) return;
    setRetrying(row.id);
    setFeedback(null);
    try {
      await retryInvoiceArchive(row.id);
      setFeedback({ error: false, text: `发票 ${row.number} 已重新排队，后台处理后更新结果。` });
    } catch (error) {
      setFeedback({ error: true, text: error instanceof Error ? error.message : "重新归档提交失败" });
    } finally {
      setRetrying("");
      setRefresh((value) => value + 1);
    }
  }

  const data = state.kind === "ready" ? state.data : null;
  const current = STATES.find((item) => item.value === query.state) ?? STATES[0];
  return (
    <div className="matching-page">
      <LiveRefreshNotice error={live.error} />
      {data?.notice && <Alert tone="warning">{data.notice}</Alert>}
      <Card className="matching-queue" aria-labelledby="invoice-archive-title">
        <CardHeader
          title={<span id="invoice-archive-title">未完成的归档 · {current.label}</span>}
          actions={
            <span className="matching-row">
              <Segmented
                label="按归档状态筛选"
                value={query.state}
                disabled={retrying !== ""}
                options={STATES.map(({ value, label }) => ({ value, label, count: data?.counts[value] }))}
                onChange={(next) => {
                  setFeedback(null);
                  change({ state: next });
                }}
              />
              <Button disabled={retrying !== ""} onClick={reload}>
                刷新
              </Button>
            </span>
          }
        />
        <div className="matching-body">
          <p className="matching-help">{current.help}</p>
          {feedback && <Alert tone={feedback.error ? "danger" : "success"}>{feedback.text}</Alert>}
          {state.kind === "loading" && <Skeleton label="正在读取归档任务" rows={2} />}
          {state.kind === "error" && (
            <ErrorState
              title="归档任务暂时无法加载"
              message={state.message}
              action={<Button onClick={reload}>重新加载</Button>}
            />
          )}
          {data && data.rows.length === 0 && <EmptyState icon="check" title={current.empty} />}
          {data && data.rows.length > 0 && (
            <InvoiceArchiveTable rows={data.rows} retrying={retrying} onRetry={(row) => void retry(row)} />
          )}
        </div>
        {data && data.total > 0 && (
          <CardFooter>
            <Pagination
              label="归档任务分页"
              total={data.total}
              unit="张"
              page={data.page}
              pageCount={data.pages}
              pageSize={data.pageSize}
              pageSizes={[10, 20, 50]}
              disabled={retrying !== ""}
              onPageChange={(page) => change({ page })}
              onPageSizeChange={(pageSize) => change({ pageSize })}
            />
          </CardFooter>
        )}
      </Card>
    </div>
  );
}
