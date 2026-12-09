import { useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardContent,
  CardHeader,
  Field,
  FilterBar,
} from "../../../shared/components/ui";
import { confirmLogisticsCutover, type LogisticsCutover } from "../api/logistics-api";
import { syncTime } from "../types/background";

export function LogisticsCutoverForm({
  state,
  onConfirmed,
}: {
  state: LogisticsCutover;
  onConfirmed: () => void;
}) {
  const [reviewed, setReviewed] = useState(false);
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const requestId = useRef<string | null>(null);
  async function submit() {
    setBusy(true);
    setError("");
    try {
      requestId.current ??= crypto.randomUUID();
      await confirmLogisticsCutover({
        requestId: requestId.current,
        legacyDigest: state.legacyDigest,
        reviewed,
        reference,
      });
      onConfirmed();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "核对确认未保存");
    } finally {
      setBusy(false);
    }
  }
  if (!state.required) return null;
  return (
    <Card>
      <CardHeader
        title="旧来源切换核对"
        description={`当前保留 ${state.legacyCount} 份旧回传来源，稳定身份算法已变化`}
      />
      <CardContent>
        <Alert
          tone={state.confirmed ? "info" : "warning"}
          title={state.confirmed ? "已留存人工核对依据" : "全量同步前需人工核对"}
        >
          {state.reason}。确认不迁移票据关联、不清除逐份来源的待复核状态，也不自动启用计划。
        </Alert>
        {state.confirmed && state.confirmation && (
          <p>
            {state.confirmation.reference} · {state.confirmation.reviewedBy} ·{" "}
            {syncTime(state.confirmation.reviewedAt)}
          </p>
        )}
        {error && (
          <Alert tone="danger" title="核对确认未保存">
            {error}
          </Alert>
        )}
      </CardContent>
      {!state.confirmed && (
        <FilterBar
          embedded
          onSubmit={() => {
            if (!busy) void submit();
          }}
          actions={
            <Button type="submit" variant="primary" disabled={busy}>
              {busy ? "保存中…" : "确认已完成人工核对"}
            </Button>
          }
        >
          <Field label="审核依据编号或说明">
            <input value={reference} disabled={busy} onChange={(event) => setReference(event.target.value)} />
          </Field>
          <Field label="已人工核对旧来源与新版 ID 的关联及开票情况">
            <input
              type="checkbox"
              checked={reviewed}
              disabled={busy}
              onChange={(event) => setReviewed(event.target.checked)}
            />
          </Field>
        </FilterBar>
      )}
    </Card>
  );
}
