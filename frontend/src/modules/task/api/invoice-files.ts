import { httpFile } from "../../../shared/api/http";

export const readInvoiceFile = (taskId: string, fileId: string, signal: AbortSignal) =>
  httpFile(`/task/${taskId}/invoice-files/${fileId}/content`, {}, signal);
