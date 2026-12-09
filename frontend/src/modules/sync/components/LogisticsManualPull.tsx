import { useRef, useState } from "react";
import { Alert, Button, CardContent, Field, FilterBar } from "../../../shared/components/ui";
import { startLogisticsJob, type LogisticsConfiguration } from "../api/logistics-api";
import { HttpError } from "../../../shared/api/http";

export function LogisticsManualPull({
  configuration,
  onStarted,
}: {
  configuration: LogisticsConfiguration;
  onStarted: () => void;
}) {
  const [containerNo, setContainerNo] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [unknown, setUnknown] = useState(false);
  const request = useRef<{ id: string; container: string } | null>(null);
  async function submit() {
    setBusy(true);
    setError("");
    setMessage("");
    // 网络应答丢失后沿用原请求编号，避免重复创建后台批次。
    request.current ??= { id: crypto.randomUUID(), container: containerNo };
    try {
      const job = await startLogisticsJob(request.current.id, request.current.container);
      setMessage(`作业 ${job.requestId}：${job.statusLabel}。关闭页面后继续执行。`);
      request.current = null;
      setUnknown(false);
      onStarted();
    } catch (reason) {
      const uncertain = !(reason instanceof HttpError && reason.status < 500);
      if (!uncertain) request.current = null;
      setUnknown(uncertain);
      setError(reason instanceof Error ? reason.message : "提交失败");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <FilterBar
        embedded
        onSubmit={() => {
          if (!busy && configuration.pull.allowed) void submit();
        }}
        actions={
          <Button type="submit" variant="primary" disabled={busy || !configuration.pull.allowed}>
            {busy ? "提交中…" : unknown ? "查询或提交原请求" : "拉取并保存"}
          </Button>
        }
      >
        <Field label="货柜号（留空查询全部）">
          <input
            value={containerNo}
            disabled={busy || unknown}
            onChange={(event) => setContainerNo(event.target.value)}
            placeholder="例如 CN-001"
          />
        </Field>
      </FilterBar>
      <CardContent>
        <p className="sync-muted">{configuration.pull.reason}</p>
        {message && (
          <Alert tone="success" title="作业已提交">
            {message}
          </Alert>
        )}
        {error && (
          <Alert tone="danger" title="提交或查询失败">
            {error}
            {unknown ? "；再次点击将沿用原请求编号。" : "；请核对条件后重新提交。"}
          </Alert>
        )}
        <small className="sync-muted">
          查询当前有效 BR 报关最终版；不支持日期筛选。整轮成功后才更新来源并核对消失资料，不自动开票。
        </small>
      </CardContent>
    </>
  );
}
