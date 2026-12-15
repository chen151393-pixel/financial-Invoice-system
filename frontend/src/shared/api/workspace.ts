/** 当前标签页只保留一个业务端。授权与生效页面由会话响应决定。 */
export type WorkspaceLine = "trade" | "ecommerce";
import { setWorkspaceLine, workspaceLine } from "./http";
const key = "invoice.workspace";

export function selectWorkspace(lines: WorkspaceLine[]) {
  let preference: string | null;
  try {
    preference = window.sessionStorage.getItem(key);
  } catch {
    preference = new URLSearchParams(window.location.search).get("workspace") ?? workspaceLine() ?? null;
  }
  const selected = lines.find((line) => line === preference) ?? lines[0];
  setWorkspaceLine(selected);
  return selected;
}

export function switchWorkspace(line: WorkspaceLine, destination: string) {
  if (line === workspaceLine()) return;
  try {
    window.sessionStorage.setItem(key, line);
  } catch {
    const url = new URL(destination, window.location.origin);
    url.searchParams.set("workspace", line);
    destination = url.pathname + url.search;
  }
  // 整页切换，旧页面上的轮询、上传和详情状态不会复用到另一端。
  window.location.replace(destination);
}
