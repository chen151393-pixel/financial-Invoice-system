import { useState } from "react";
import {
  Badge,
  Button,
  Card,
  DataTable,
  EmptyState,
  Field,
  FilterBar,
  Icon,
  Pagination,
  Tabs,
  type Column,
} from "../../shared/components/ui";
import { previewTasks, statusLabels, type PreviewStatus, type PreviewTask } from "./preview-tasks";
import { TaskPreviewDialog } from "./TaskPreviewDialog";

type Tab = "all" | PreviewStatus;

export function TaskQueuePreview() {
  const [rows, setRows] = useState(previewTasks);
  const [status, setStatus] = useState<Tab>("all");
  const [keywordInput, setKeywordInput] = useState("");
  const [lineInput, setLineInput] = useState("");
  const [filter, setFilter] = useState({ keyword: "", line: "" });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(4);
  const [editing, setEditing] = useState<PreviewTask>();
  const [notice, setNotice] = useState("");

  // 此处只操作此页面的演示数据。正式列表由接口返回筛选结果与统计。
  const matches = rows.filter(
    (row) =>
      (!filter.line || row.line === filter.line) &&
      `${row.id} ${row.supplier} ${row.owner}`.toLowerCase().includes(filter.keyword.toLowerCase()),
  );
  const filtered = status === "all" ? matches : matches.filter((row) => row.status === status);
  const maxPage = Math.max(1, Math.ceil(filtered.length / pageSize));
  const columns: Column<PreviewTask>[] = [
    {
      key: "supplier",
      header: "供应商 / 单号",
      render: (row) => (
        <span className="kit-task-identity">
          <strong>{row.supplier}</strong>
          <small>{row.id}</small>
        </span>
      ),
    },
    {
      key: "status",
      header: "当前状态",
      render: (row) => <Badge tone={statusLabels[row.status].tone}>{statusLabels[row.status].label}</Badge>,
    },
    { key: "amount", header: "应开金额", width: "18%", align: "right", render: (row) => row.amount },
    { key: "owner", header: "采购负责人", width: "15%", render: (row) => row.owner },
    { key: "line", header: "业务端", width: "12%", render: (row) => row.line },
    {
      key: "actions",
      header: "操作",
      align: "right",
      render: (row) => (
        <Button
          variant="ghost"
          size="sm"
          aria-label={`查看${row.supplier}的任务`}
          onClick={() => setEditing(row)}
        >
          查看任务
          <Icon name="chevronRight" />
        </Button>
      ),
    },
  ];

  function clearFilters() {
    setKeywordInput("");
    setLineInput("");
    setFilter({ keyword: "", line: "" });
    setStatus("all");
    setPage(1);
  }

  function saveOwner(taskId: string, owner: string) {
    setRows((current) => current.map((row) => (row.id === taskId ? { ...row, owner } : row)));
    setEditing(undefined);
    setNotice(`${taskId} 的演示负责人已更新为${owner}。`);
    setPage(1);
  }

  return (
    <section id="queue" className="kit-section" aria-labelledby="kit-queue-title">
      <div className="kit-section-heading">
        <h2 id="kit-queue-title">开票跟进</h2>
        <p>按状态、业务端或关键词查找任务，打开任务即可试改采购分工。</p>
      </div>
      <Card className="kit-queue">
        <div className="kit-queue__tabs">
          <Tabs
            label="任务状态"
            items={[
              { key: "all", label: "全部任务", count: matches.length },
              ...(["notify", "documents", "done"] as const).map((key) => ({
                key,
                label: statusLabels[key].label,
                count: matches.filter((row) => row.status === key).length,
              })),
            ]}
            value={status}
            onChange={(value) => {
              setStatus(value);
              setPage(1);
            }}
          />
        </div>
        <FilterBar
          embedded
          onSubmit={() => {
            setFilter({ keyword: keywordInput.trim(), line: lineInput });
            setPage(1);
          }}
          actions={
            <>
              <Button type="submit" variant="primary">
                <Icon name="search" />
                查询
              </Button>
              <Button onClick={clearFilters}>重置</Button>
            </>
          }
        >
          <Field label="关键词" grow>
            <input
              type="search"
              value={keywordInput}
              placeholder="输入供应商、单号或负责人"
              onChange={(event) => setKeywordInput(event.target.value)}
            />
          </Field>
          <Field label="业务端">
            <select value={lineInput} onChange={(event) => setLineInput(event.target.value)}>
              <option value="">全部业务端</option>
              <option>电商</option>
              <option>外贸</option>
            </select>
          </Field>
        </FilterBar>
        <div className="kit-queue__notice" role="status">
          {notice && (
            <>
              <Icon name="check" />
              {notice}
            </>
          )}
        </div>
        {filtered.length > 0 ? (
          <DataTable
            label="演示开票任务"
            columns={columns}
            rows={filtered.slice((page - 1) * pageSize, page * pageSize)}
            rowKey={(row) => row.id}
            minWidth={0}
          />
        ) : (
          <EmptyState
            title="没有找到符合条件的任务"
            description="可清除筛选条件，再查看全部演示任务。"
            action={<Button onClick={clearFilters}>清除筛选</Button>}
          />
        )}
        <Pagination
          label="开票任务分页"
          total={filtered.length}
          page={page}
          pageCount={maxPage}
          pageSize={pageSize}
          pageSizes={[4, 8]}
          onPageChange={setPage}
          onPageSizeChange={(size) => {
            setPageSize(size);
            setPage(1);
          }}
        />
      </Card>
      {editing && (
        <TaskPreviewDialog task={editing} onClose={() => setEditing(undefined)} onSave={saveOwner} />
      )}
    </section>
  );
}
