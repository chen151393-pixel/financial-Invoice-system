// 与后端 matching 模块 invoice_archive_vo 一致；状态文字和能否重新归档由后端给出。
import type { Capability } from "./matching";

export type ArchiveState = "failed" | "retrying" | "waiting";

export interface InvoiceArchiveRow {
  id: string;
  invoiceId: string;
  number: string;
  seller: string;
  date: string | null;
  state: string;
  stateLabel: string;
  attempts: number;
  reason: string;
  nextAttemptAt: string | null;
  updatedAt: string;
  retry: Capability;
}

export interface InvoiceArchiveList {
  enabled: boolean;
  notice: string;
  counts: Record<ArchiveState, number>;
  rows: InvoiceArchiveRow[];
  total: number;
  page: number;
  pageSize: number;
  pages: number;
}

export interface InvoiceArchiveQuery {
  state: ArchiveState;
  page: number;
  pageSize: number;
}
