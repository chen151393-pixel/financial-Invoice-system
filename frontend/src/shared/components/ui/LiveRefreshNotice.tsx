import { Alert } from "./States";

/** 自动刷新失败时保留当前内容，并明确当前显示的是上次成功数据。 */
export function LiveRefreshNotice({ error, paused }: { error?: string; paused?: boolean }) {
  if (error) return <Alert tone="warning">{error}</Alert>;
  return paused ? <Alert tone="info">自动更新已暂停，完成当前编辑或确认后恢复。</Alert> : null;
}
