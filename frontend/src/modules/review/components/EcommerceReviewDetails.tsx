import { useEffect, useState } from "react";
import { Alert, Button, Dialog, ErrorState, Field, Skeleton } from "../../../shared/components/ui";
import {
  getEcommerceReviewDetail,
  approveEcommerceFinance,
  type EcommerceReviewSummary,
  type EcommerceReviewDetail,
} from "../ecommerce-review-api";
import { EcommerceReviewRows } from "./EcommerceReviewRows";

type State =
  | { kind: "loading" }
  | { kind: "ready"; data: EcommerceReviewDetail }
  | { kind: "error"; message: string };

function useDetail(id: string) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void getEcommerceReviewDetail(id, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ kind: "ready", data });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ kind: "error", message: error instanceof Error ? error.message : "请稍后重试" });
        }
      });
    return () => controller.abort();
  }, [id, attempt]);

  return {
    state,
    retry: () => {
      setState({ kind: "loading" });
      retry((value) => value + 1);
    },
  };
}

function DetailContent({ state, retry }: ReturnType<typeof useDetail>) {
  if (state.kind === "loading") return <Skeleton label="正在读取报关项与子采购行" />;
  if (state.kind === "error") {
    return (
      <ErrorState
        title="报关明细加载失败"
        message={state.message}
        action={<Button onClick={retry}>重新读取明细</Button>}
      />
    );
  }
  const { finance } = state.data;
  return (
    <>
      {finance.approvedBy && (
        <div className="fr-progress-detail">
          <p>
            {finance.reason} · {finance.approvedBy} ·{" "}
            {new Date(finance.approvedAt).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai" })}（北京时间）
          </p>
          {finance.note && <p>审核说明：{finance.note}</p>}
        </div>
      )}
      <EcommerceReviewRows detail={state.data} />
    </>
  );
}

export function EcommerceReviewDetails({ id }: { id: string }) {
  const detail = useDetail(id);
  return <DetailContent {...detail} />;
}

export function EcommerceFinanceDialog({
  row,
  onClose,
  onRefresh,
}: {
  row: EcommerceReviewSummary;
  onClose: () => void;
  onRefresh: () => void;
}) {
  const detail = useDetail(row.id);
  const finance = detail.state.kind === "ready" ? detail.state.data.finance : undefined;
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<EcommerceReviewDetail>();
  async function submit() {
    if (!finance?.allowed || busy || saved || error) return;
    setBusy(true);
    try {
      setSaved(await approveEcommerceFinance(row.id, finance.token, note));
      onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "审核结果暂无法确认，请刷新列表后核实");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      className="fr-purchase-dialog"
      busy={busy}
      title={`${row.approvalProgress.supplement ? "补做财务审核" : "电商财务审核"} · ${row.containerNo} · ${row.declarationNo}`}
      onClose={() => {
        onClose();
        if (error || (finance && !finance.allowed)) onRefresh();
      }}
    >
      <div className="fr-purchase-dialog__body">
        {saved ? (
          <Alert tone="success">{saved.finance.reason}</Alert>
        ) : (
          <>
            {finance && (
              <p className="fr-purchase-dialog__hint">
                {row.title} · {finance.reason}
              </p>
            )}
            <DetailContent {...detail} />
            {error && <Alert tone="danger">{error}</Alert>}
            {finance?.allowed && !error && (
              <div className="fr-progress-detail">
                <Field label="审核说明（选填）" grow>
                  <input
                    maxLength={300}
                    value={note}
                    disabled={busy}
                    onChange={(event) => setNote(event.target.value)}
                  />
                </Field>
                <Button variant="primary" disabled={busy} onClick={submit}>
                  {busy ? "正在审核…" : finance.supplement ? "整单补审通过" : "整单审核通过"}
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </Dialog>
  );
}
