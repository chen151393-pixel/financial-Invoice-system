import { http } from "../../../shared/api/http";
import type { TaskUploadScope } from "../../../shared/api/task-upload-scope";
import type { InvoiceFileItem, InvoiceFileUpload } from "../types/invoice-file";

// 详情上传与补填票号共用同一范围，列表批量上传不传范围。
export const uploadInvoiceFiles = (files: InvoiceFileUpload[], taskScope?: TaskUploadScope) =>
  http<{ items: InvoiceFileItem[] }>("/matching/invoice-files/upload", "POST", { files, taskScope });
