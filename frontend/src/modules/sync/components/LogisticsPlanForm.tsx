import { useState } from "react";
import { Alert, Button, CardContent, Field, FilterBar } from "../../../shared/components/ui";
import { saveLogisticsPlan, type LogisticsConfiguration } from "../api/logistics-api";

export function LogisticsPlanForm({
  configuration,
  onSaved,
}: {
  configuration: LogisticsConfiguration;
  onSaved: () => void;
}) {
  const [enabled, setEnabled] = useState(configuration.plan.enabled);
  const [times, setTimes] = useState(configuration.plan.times.join(", "));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    setBusy(true);
    setError("");
    try {
      await saveLogisticsPlan({
        revision: configuration.plan.revision,
        enabled,
        times: times.split(/[,，]/).map((value) => value.trim()),
      });
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "保存失败");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div>
      <FilterBar
        embedded
        onSubmit={() => {
          if (!busy && configuration.save.allowed) void submit();
        }}
        actions={
          <Button type="submit" variant="primary" disabled={busy || !configuration.save.allowed}>
            {busy ? "保存中…" : "保存同步计划"}
          </Button>
        }
      >
        <Field label="启用定时同步">
          <input
            type="checkbox"
            checked={enabled}
            disabled={busy}
            onChange={(event) => setEnabled(event.target.checked)}
          />
        </Field>
        <Field label="每日执行时点（北京时间）">
          <input
            value={times}
            disabled={busy}
            onChange={(event) => setTimes(event.target.value)}
            placeholder="02:00, 14:00"
          />
        </Field>
      </FilterBar>
      <CardContent>
        {configuration.plan.pauseReason && (
          <Alert tone="warning" title="计划停用说明">
            {configuration.plan.pauseReason}
          </Alert>
        )}
        {configuration.cutover && !configuration.cutover.confirmed && (
          <Alert tone="warning" title="全量同步尚未放行">
            {configuration.cutover.reason}
          </Alert>
        )}
        <p className="sync-muted">
          每轮检查当前全部有效 BR 资料，每日最多 8 个时点，用逗号分隔。没有日期回扫或增量水位。
        </p>
        {!configuration.pull.allowed && (
          <Alert tone="warning" title="启用前需完成配置">
            {configuration.pull.reason}
          </Alert>
        )}
        {error && (
          <Alert tone="danger" title="计划未保存">
            {error}
          </Alert>
        )}
      </CardContent>
    </div>
  );
}
