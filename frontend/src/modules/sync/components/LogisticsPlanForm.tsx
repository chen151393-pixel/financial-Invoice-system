import { useState } from "react";
import { Alert, Button } from "../../../shared/components/ui";
import { saveLogisticsPlan, type LogisticsConfiguration } from "../api/logistics-api";
import { SyncScheduleFields, type ScheduleValue } from "./SyncScheduleFields";

/**
 * 物流系统定时计划表单：时间筛选复用 NS 与柠檬云共用的 SyncScheduleFields，
 * 保持一致的执行时点标签与回扫天数布局；同步范围固定为 BR 最终版，不提供额外勾选。
 * 可否保存由后端 allowed/reason 与保存时校验决定，前端不自行推断。
 */
export function LogisticsPlanForm({
  configuration,
  onSaved,
}: {
  configuration: LogisticsConfiguration;
  onSaved: () => void;
}) {
  const [value, setValue] = useState<ScheduleValue>({
    enabled: configuration.plan.enabled,
    times: configuration.plan.times,
    lookbackDays: configuration.plan.lookbackDays ?? 7,
  });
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
        lookbackDays: value.lookbackDays,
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
          <SyncScheduleFields
            value={value}
            change={(part) => setValue((current) => ({ ...current, ...part }))}
            disabled={busy}
            dateLabel="实际装柜日期"
            lookbackHint="包括执行当天；更早装柜的资料变化请在“手动补拉”页按日期拉取。"
          />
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
        <small>
          每次执行按北京时间计算最近 N 个自然日，包含执行当天；只查询实际装柜日期落在该范围的当前有效 BR
          资料。每日最多 8 个时点。
        </small>
        <div className="sync-background__actions">
          <Button type="submit" variant="primary" disabled={busy || !configuration.save.allowed}>
            {busy ? "正在处理…" : "保存同步计划"}
          </Button>
        </div>
      </div>
    </form>
  );
}
