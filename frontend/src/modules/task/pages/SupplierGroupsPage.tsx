import { useCallback, useState, type ReactNode } from "react";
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
  Skeleton,
} from "../../../shared/components/ui";
import { SupplierScope } from "../components/SupplierScope";
import { SupplierProfileStats } from "../components/SupplierProfileStats";
import { SupplierProfilesTable } from "../components/SupplierProfilesTable";
import { SupplierProfileSearch } from "../components/SupplierProfileSearch";
import { SupplierConfigurationDialog } from "../components/SupplierConfigurationDialog";
import { SupplierOwnerBatchDialog } from "../components/SupplierOwnerBatchDialog";
import { useSupplierProfiles } from "../hooks/useSupplierProfiles";
import type { SupplierProfile, SupplierProfileList } from "../types/supplier-group";
import type { OwnerItem } from "../types/supplier-owner";
import "./task.css";
import "./supplier-groups.css";

export interface SupplierMasterEditorProps {
  businessLine: "trade" | "ecommerce";
  initial?: { supplierId: number; name: string; revision: number; nsBacked: boolean };
  onClose: () => void;
  onSaved: () => void;
}

export function SupplierGroupsPage({
  renderMasterEditor,
}: {
  renderMasterEditor?: (props: SupplierMasterEditorProps) => ReactNode;
}) {
  const [master, setMaster] = useState<SupplierProfile | "new" | null>(null);
  const [active, setActive] = useState<SupplierProfile | null>(null);
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  const [batch, setBatch] = useState<OwnerItem[] | null>(null);
  const [selection, setSelection] = useState<{ queryKey: string; ids: string[] }>({ queryKey: "", ids: [] });
  const { query, state, change, reload, liveError } = useSupplierProfiles(
    active !== null || master !== null || batch !== null || selection.ids.length > 0,
  );
  const queryKey = JSON.stringify(query);
  if (selection.queryKey !== queryKey) setSelection({ queryKey, ids: [] });
  const selected = selection.queryKey === queryKey ? selection.ids : [];
  const selectedPairs =
    state.kind === "ready"
      ? state.data.items.flatMap((item) =>
          (item.owners || []).filter((owner) => !owner.purchaseTitle && selected.includes(item.supplierId)),
        )
      : [];
  function refresh() {
    setSelection({ queryKey, ids: [] });
    reload();
  }
  const changeQuery: typeof change = (patch) => {
    setSelection({ queryKey, ids: [] });
    change(patch);
  };
  const [counts, setCounts] = useState<SupplierProfileList["counts"] | null>(null);
  if (state.kind === "ready" && state.data.counts !== counts) setCounts(state.data.counts);
  const ecommerce = query.businessLine === "ecommerce";
  const onBusy = useCallback((value: boolean) => setBusy(value), []);
  function open(item: SupplierProfile) {
    setFeedback("");
    setSelection({ queryKey, ids: [] });
    setActive(item);
  }
  return (
    <div className="it-page sg-page">
      <SupplierScope
        disabled={busy || master !== null || active !== null || batch !== null || state.kind === "loading"}
      />
      <LiveRefreshNotice error={liveError} />
      {counts && (
        <SupplierProfileStats
          counts={counts}
          status={query.status}
          disabled={busy || master !== null}
          onSearch={changeQuery}
        />
      )}
      {feedback && (
        <div role="status">
          <Alert tone="success">{feedback}</Alert>
        </div>
      )}
      {master &&
        renderMasterEditor?.({
          businessLine:
            master === "new" ? (ecommerce ? "ecommerce" : "trade") : master.businessLine || "trade",
          initial:
            master === "new"
              ? undefined
              : {
                  supplierId: Number(master.supplierId),
                  name: master.supplierName,
                  revision: master.masterRevision,
                  nsBacked: Boolean(master.nsInternalId),
                },
          onClose: () => setMaster(null),
          onSaved: () => {
            setMaster(null);
            setFeedback(master === "new" ? "供应商及本次填写的配置已保存。" : "供应商名称已保存。");
            reload();
          },
        })}
      <Card className="sg-panel">
        <CardHeader
          title="供应商通知、开票群与人员分工"
          description={state.kind === "ready" ? `共 ${state.data.total} 家供应商` : undefined}
          actions={
            <>
              {state.kind === "ready" && <span className="sg-manage">{state.data.manage.reason}</span>}
              {(query.businessLine === "trade" || ecommerce) && renderMasterEditor && (
                <Button
                  variant="primary"
                  disabled={busy || state.kind !== "ready" || !state.data.manage.allowed}
                  onClick={() => setMaster("new")}
                >
                  新增{ecommerce ? "电商" : "外贸"}供应商
                </Button>
              )}
            </>
          }
        />
        <SupplierProfileSearch
          key={JSON.stringify(query)}
          query={query}
          busy={state.kind === "loading" || busy}
          onSearch={changeQuery}
          onRefresh={refresh}
          selectedCount={selectedPairs.length}
          onBatchOwners={
            state.kind === "ready" && state.data.manage.allowed && state.data.bulkOwners?.allowed !== false
              ? () => setBatch(selectedPairs)
              : undefined
          }
        />
        {state.kind === "loading" && <Skeleton label="正在读取供应商配置" />}
        {state.kind === "error" && (
          <ErrorState
            title="供应商列表暂时无法加载"
            message={state.message}
            action={<Button onClick={refresh}>重新加载</Button>}
          />
        )}
        {state.kind === "ready" && (
          <>
            {state.data.items.length ? (
              <SupplierProfilesTable
                items={state.data.items}
                disabled={busy || master !== null || !state.data.manage.allowed}
                selectedId={active?.supplierId}
                onEdit={open}
                onEditMaster={renderMasterEditor ? setMaster : undefined}
                selected={selected}
                onSelect={
                  state.data.bulkOwners?.allowed === false
                    ? undefined
                    : (ids) => setSelection({ queryKey, ids })
                }
              />
            ) : (
              <EmptyState
                title="没有符合条件的供应商"
                description={
                  query.businessLine === "all"
                    ? "可调整筛选条件；新增供应商请先选择外贸或电商业务归属。"
                    : `可调整筛选条件，或新增${ecommerce ? "电商" : "外贸"}供应商后在本页维护。`
                }
              />
            )}
            <CardFooter>
              <Pagination
                label="供应商维护分页"
                total={state.data.total}
                page={state.data.page}
                pageCount={state.data.pages}
                pageSize={state.data.pageSize}
                pageSizes={[10, 20, 50]}
                onPageChange={(page) => changeQuery({ page })}
                onPageSizeChange={(pageSize) => changeQuery({ pageSize })}
              />
            </CardFooter>
          </>
        )}
      </Card>
      {active && (
        <SupplierConfigurationDialog
          key={`${active.businessLine}:${active.supplierId}`}
          supplierId={active.supplierId}
          businessLine={active.businessLine || "trade"}
          onBusy={onBusy}
          onClose={() => setActive(null)}
          onSaved={(message) => {
            setActive(null);
            setFeedback(message);
            // 弹窗关闭后恢复列表自动读取，保留触发按钮供模态关闭时恢复焦点。
          }}
        />
      )}
      {batch && (
        <SupplierOwnerBatchDialog
          items={batch}
          businessLine={ecommerce ? "ecommerce" : "trade"}
          onBusy={onBusy}
          onClose={() => setBatch(null)}
          onSaved={(message) => {
            setBatch(null);
            setFeedback(message);
            refresh();
          }}
        />
      )}
    </div>
  );
}
