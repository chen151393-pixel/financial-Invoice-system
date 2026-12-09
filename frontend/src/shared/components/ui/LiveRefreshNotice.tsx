import { Alert } from "./States";

/** 自动刷新失败时保留当前内容，并明确当前显示的是上次成功数据。 */
export function LiveRefreshNotice({ error }: { error?: string }) {
  return error ? <Alert tone="warning">{error}</Alert> : null;
}
