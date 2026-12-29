import type { Capability } from "./task";

export interface TaskInvoiceFile {
  invoiceId: string;
  invoiceNumber: string;
  recordNumber: string;
  orderNumbers: string[];
  orderIds?: string[];
  uploaded: boolean;
  // 查看原件所需的文件记录与所属任务；尚未归档时为空
  fileId?: string | null;
  taskId?: string | null;
  filename: string;
  archivePath: string | null;
  uploadedAt: string | null;
  uploadedBy: string;
}

export interface TaskInvoiceOrder {
  orderId: string;
  orderNumber: string;
  recordNumber: string;
  invoices: TaskInvoiceFile[];
}

export interface TaskInvoiceFiles {
  items: TaskInvoiceFile[];
  orders?: TaskInvoiceOrder[];
  pendingCount: number;
  summary: string;
  archiveStatus?: "unmatched" | "missing" | "ready";
  archiveStatusLabel?: string;
  upload: Capability;
}
