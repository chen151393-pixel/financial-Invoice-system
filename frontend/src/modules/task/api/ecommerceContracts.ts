import { http, httpFile } from "../../../shared/api/http";
import type { ContractPreview, TaskDetail } from "../types/task";

type ContractTarget = TaskDetail | string;

function scope(detail: ContractTarget) {
  if (typeof detail === "string") return {};
  return {
    grouped: !!detail.grouped,
    completed: detail.task.status === "completed",
    scopeRevision: detail.scopeRevision ?? "",
  };
}

export function previewContract(detail: ContractTarget, orderId: string, signal: AbortSignal) {
  const taskId = typeof detail === "string" ? detail : detail.task.id;
  return http<ContractPreview>(`/task/${taskId}/contracts/${orderId}/preview`, "POST", scope(detail), signal);
}

export async function downloadContracts(
  detail: ContractTarget,
  signal: AbortSignal,
  orderId?: string,
  previewSha256?: string,
) {
  const suffix = orderId ? `${orderId}/download` : "archive";
  const taskId = typeof detail === "string" ? detail : detail.task.id;
  const file = await httpFile(
    `/task/${taskId}/contracts/${suffix}`,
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
