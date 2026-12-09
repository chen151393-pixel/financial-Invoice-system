import { http } from "../../shared/api/http";
import { readImportFile } from "../../shared/api/import-file";
import type {
  CustomsApproveResult,
  CustomsImportHistory,
  CustomsImportJob,
  CustomsReceipt,
  CustomsReceiptList,
  CustomsReceiptQuery,
} from "./customs-types";

export const queryCustomsLastImport = (signal?: AbortSignal) =>
  http<CustomsImportHistory>(
    "/review/customs-receipts/import-history?page=1&pageSize=1",
    "GET",
    undefined,
    signal,
  );

export const queryCustomsReceipts = (query: CustomsReceiptQuery, signal?: AbortSignal) =>
  http<CustomsReceiptList>(
    "/review/customs-receipts/query",
    "POST",
    {
      ...query,
      contractNo: query.contractNo || undefined,
      exportFrom: query.exportFrom || null,
      exportTo: query.exportTo || null,
    },
    signal,
  );

// 上传原文件与批次抬头编号；名称核实、列识别、校验、换版与比对全部在后端完成。
export async function importCustomsReceipt(file: File, titleId: string) {
  const body = await readImportFile(file);
  return http<CustomsImportJob>("/review/customs-receipts/import", "POST", { ...body, titleId });
}

export const queryCustomsTitles = (search: string, signal?: AbortSignal) =>
  http<{ items: { id: string; name: string }[] }>(
    `/review/customs-receipts/titles?search=${encodeURIComponent(search)}`,
    "GET",
    undefined,
    signal,
  );

export const queryCustomsImports = (signal?: AbortSignal) =>
  http<{ items: CustomsImportJob[] }>("/review/customs-receipts/imports", "GET", undefined, signal);

export const approveCustomsReceipts = (items: CustomsReceipt[], note: string) =>
  http<CustomsApproveResult>("/review/customs-receipts/approve-batch", "POST", {
    items: items.map((item) => ({ id: item.id, token: item.approval.token })),
    method: "manual",
    note,
  });
