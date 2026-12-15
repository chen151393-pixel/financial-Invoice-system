import type { ComponentType } from "react";
import { http } from "../../shared/api/http";
import type { SearchCriteria } from "./components/FinanceSearchForm";

export type EcommerceReviewStatus = "all" | "generated" | "pending";
export type EcommerceReviewQuery = SearchCriteria & {
  status: EcommerceReviewStatus;
  page: number;
  pageSize: number;
};

export interface EcommerceReviewSummary {
  id: string;
  containerNo: string;
  declarationNo: string;
  title: string;
  sourceVersion: string;
  loadingDate: string | null;
  orderCount: number;
  purchaseLineCount: number;
}

export interface EcommerceReviewResult {
  items: EcommerceReviewSummary[];
  counts: Record<EcommerceReviewStatus, number>;
  total: number;
  page: number;
  pages: number;
  pageSize: number;
}

interface EcommerceLine {
  id: string;
  itemCode: string;
  name: string;
  model: string;
  quantity: string | null;
  unit: string;
  unitPrice: string | null;
  amount: string | null;
  currency: string;
}

export interface EcommercePurchaseLine extends EcommerceLine {
  orderNo: string;
  supplier: string;
  packingLineId: string;
}

export type ContractButton = ComponentType<{ taskId: string; orderId: string }>;

export interface EcommercePurchaseGroup extends EcommercePurchaseLine {
  contract: {
    orderId: string;
    taskId: string;
    filename: string;
    number: string;
    lineNos: string[];
  } | null;
  members: EcommercePurchaseLine[];
}

export interface EcommerceDeclarationLine extends EcommerceLine {
  lineNo: string;
  purchases: EcommercePurchaseGroup[];
}

export interface EcommerceReviewDetail {
  lines: EcommerceDeclarationLine[];
  unlinked: EcommercePurchaseLine[];
  notice: string | null;
}

export function queryEcommerceReview(query: EcommerceReviewQuery, signal: AbortSignal) {
  const { createdFrom, createdTo, ...criteria } = query;
  return http<EcommerceReviewResult>(
    "/review/ecommerce/query",
    "POST",
    { ...criteria, startDate: createdFrom || null, endDate: createdTo || null },
    signal,
  );
}

export function getEcommerceReviewDetail(id: string, signal: AbortSignal) {
  return http<EcommerceReviewDetail>(
    `/review/ecommerce/declarations/${encodeURIComponent(id)}`,
    "GET",
    undefined,
    signal,
  );
}
