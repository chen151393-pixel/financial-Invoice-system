import { http } from "../../shared/api/http";
import type {
  AllocationProgress,
  BillSplit,
  ConfirmBody,
  InvoiceReadiness,
  ResolveBody,
  TaskDetail,
  TaskList,
  TaskQuery,
} from "./types";

export const listTasks = (query: TaskQuery, signal?: AbortSignal) =>
  http<TaskList>(
    `/writeback/tasks?${new URLSearchParams(Object.entries(query).map(([key, value]) => [key, String(value)]))}`,
    "GET",
    undefined,
    signal,
  );
export const getTask = (id: string) => http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}`);
export const refreshTask = (id: string, revision: number) =>
  http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}/refresh`, "POST", { revision });
export const allocationProgress = (
  id: string,
  revision: number,
  billSplits: BillSplit[],
  signal?: AbortSignal,
) =>
  http<AllocationProgress>(
    `/writeback/tasks/${encodeURIComponent(id)}/allocation-progress`,
    "POST",
    { revision, billSplits },
    signal,
  );
export const confirmPlan = (id: string, body: ConfirmBody) =>
  http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}/confirm`, "POST", body);
export const confirmPreview = (id: string, revision: number) =>
  http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}/preview/confirm`, "POST", {
    revision,
    confirmScope: true,
  });
export const executeWrite = (id: string, revision: number) =>
  http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}/execute`, "POST", { revision });
// 部分写入时补写账单：只更新账单累计与关联发票，不新建 NS 发票记录；写操作不自动重试
export const repairBills = (id: string, revision: number) =>
  http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}/repair`, "POST", { revision });
export const resolveWrite = (id: string, body: ResolveBody) =>
  http<TaskDetail>(`/writeback/tasks/${encodeURIComponent(id)}/resolve`, "POST", body);
export const invoiceReadiness = (id: string) =>
  http<InvoiceReadiness>(`/writeback/invoices/${encodeURIComponent(id)}`);
export const recheckInvoice = (id: string) =>
  http<InvoiceReadiness>(`/writeback/invoices/${encodeURIComponent(id)}/recheck`, "POST");
