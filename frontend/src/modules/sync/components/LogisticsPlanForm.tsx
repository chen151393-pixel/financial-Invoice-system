import { useState } from "react";
import { Alert, Button } from "../../../shared/components/ui";
import { saveLogisticsPlan, type LogisticsConfiguration } from "../api/logistics-api";
import { SyncTimeFields } from "./SyncScheduleFields";

export function LogisticsPlanForm({
  configuration,
  onSaved,
}: {
  configuration: LogisticsConfiguration;
  onSaved: () => void;
}) {
  const [value, setValue] = useState({
    enabled: configuration.plan.enabled,
    times: configuration.plan.times,
  });
  const [days, setDays] = useState(String(configuration.plan.lookbackDays ?? ""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    setBusy(true);
    setError("");
    try {
      await saveLogisticsPlan({
        revision: configuration.plan.revision,
        enabled: value.enabled,
        times: value.times,
        lookbackDays: days === "" ? null : Number(days),
      });
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "保存失败");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      className="sync-background__form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy && configuration.save.allowed) void submit();
      }}
    >
      <div className="sync-background__fields">
        <div className="sync-background__column">
          <SyncTimeFields
            value={value}
            change={(part) => setValue((current) => ({ ...current, ...part }))}
            disabled={busy}
          />
          <fieldset disabled={busy} className="sync-background__scope">
            <legend>扫描范围</legend>
            <label>
              回扫天数（可选）
              <input
                type="number"
                placeholder="全量"
                aria-describedby="logistics-range-hint"
                value={days}
                onChange={(event) => setDays(event.target.value)}
              />
            </label>
            <p id="logistics-range-hint">
              留空时全量扫描，历史货柜补号后也能同步。填写 1 至 366 天则按实际装柜日期回扫，包含执行当天。
            </p>
          </fieldset>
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
          {!configuration.pull.allowed && (
            <Alert tone="warning" title="启用前需完成配置">
              {configuration.pull.reason}
            </Alert>
          )}
          {error && (
            <Alert tone="danger" title="保存失败">
              {error}
            </Alert>
          )}
        </div>
      </div>
      <div className="sync-background__foot">
        <small>每天按所选时间同步已确认并补齐报关单号的 BR 最终版。</small>
        <div className="sync-background__actions">
          <Button type="submit" variant="primary" disabled={busy || !configuration.save.allowed}>
            {busy ? "正在处理…" : "保存同步计划"}
          </Button>
        </div>
      </div>
    </form>
  );
}
