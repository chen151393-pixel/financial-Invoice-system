import type { Capability } from "./task";

export interface TaskInvoiceFile {
  invoiceId: string;
  invoiceNumber: string;
  recordNumber: string;
  orderNumbers: string[];
  orderIds?: string[];
  invoiceDate?: string | null;
  // 整张发票的价税合计，不是某张子采购单的已收金额
  amount?: string | null;
  currency?: string;
  uploaded: boolean;
  // 查看原件所需的文件记录与所属任务；尚未归档时为空
  fileId?: string | null;
  taskId?: string | null;
  filename: string;
  archivePath: string | null;
  uploadedAt: string | null;
  uploadedBy: string;
}

export type OrderReceiptStatus = "" | "open" | "partial" | "received" | "closed" | "review" | "superseded";

export interface TaskInvoiceOrder {
  orderId: string;
  orderNumber: string;
  recordNumber: string;
  // 该子采购单在所属任务内的收票汇总与结论，均由后端给出
  taskId?: string;
  expectedAmount?: string | null;
  receivedAmount?: string | null;
  outstandingAmount?: string | null;
  currency?: string;
  receiptStatus?: OrderReceiptStatus;
  receiptStatusLabel?: string;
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
