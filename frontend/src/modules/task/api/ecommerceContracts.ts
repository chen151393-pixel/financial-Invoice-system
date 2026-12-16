import { http, httpFile } from "../../../shared/api/http";
import type { ContractPreview, TaskDetail } from "../types/task";

function scope(detail: TaskDetail) {
  return {
    grouped: !!detail.grouped,
    completed: detail.task.status === "completed",
    scopeRevision: detail.scopeRevision ?? "",
  };
}

export function previewContract(detail: TaskDetail, orderId: string, signal: AbortSignal) {
  return http<ContractPreview>(
    `/task/${detail.task.id}/contracts/${orderId}/preview`,
    "POST",
    scope(detail),
    signal,
  );
}

export async function downloadContracts(
  detail: TaskDetail,
  signal: AbortSignal,
  orderId?: string,
  previewSha256?: string,
) {
  const suffix = orderId ? `${orderId}/download` : "archive";
  const file = await httpFile(
    `/task/${detail.task.id}/contracts/${suffix}`,
    { ...scope(detail), previewSha256 },
    signal,
  );
  if (signal.aborted) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file.blob);
  link.download = file.filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
