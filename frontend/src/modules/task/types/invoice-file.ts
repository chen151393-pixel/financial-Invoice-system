import type { Capability } from "./task";

export interface TaskInvoiceFile {
  invoiceId: string;
  invoiceNumber: string;
  recordNumber: string;
  orderNumbers: string[];
  uploaded: boolean;
  filename: string;
  archivePath: string | null;
  uploadedAt: string | null;
  uploadedBy: string;
}

export interface TaskInvoiceFiles {
  items: TaskInvoiceFile[];
  pendingCount: number;
  summary: string;
  upload: Capability;
}
