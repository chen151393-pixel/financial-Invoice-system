import { http } from "../../../shared/api/http";
import type { InvoiceArchiveList, InvoiceArchiveQuery, InvoiceArchiveRow } from "../types/invoice-archive";

export const getInvoiceArchives = (query: InvoiceArchiveQuery, signal?: AbortSignal) => {
  const params = new URLSearchParams({
    state: query.state,
    page: String(query.page),
    pageSize: String(query.pageSize),
  });
  return http<InvoiceArchiveList>(`/matching/invoice-archives?${params}`, "GET", undefined, signal);
};

// 只重新排队，下载和核对由后台任务执行，不代表已归档成功。
export const retryInvoiceArchive = (id: string) =>
  http<InvoiceArchiveRow>(`/matching/invoice-archives/${encodeURIComponent(id)}/retry`, "POST", {});
