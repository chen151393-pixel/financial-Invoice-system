import type { ApprovalProgress } from "./approval-progress";
import { http } from "../../shared/api/http";
import type { SearchCriteria } from "./components/FinanceSearchForm";

export type EcommerceReviewStatus =
  | "all"
  | "generated"
  | "pending"
  | "waiting_review"
  | "waiting_customs"
  | "waiting_finance"
  | "finance_supplement"
  | "anomaly"
  | "unit_mismatch"
  | "auto"
  | "customs_approved"
  | "finance_approved"
  | "approved_this_month"
  | "task_created";
export type EcommerceReviewQuery = Omit<SearchCriteria, "purchaseOrderNo"> & {
  containerNo: string;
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
  approvalProgress: ApprovalProgress;
  anomalyReason?: string;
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
  purchaseOrderNos?: string[];
  supplier: string;
  packingLineId: string;
}

export interface EcommercePurchaseGroup extends EcommercePurchaseLine {
  contract: {
    orderId: string;
    filename: string;
    number: string;
    lineNos: string[];
  } | null;
  members: EcommercePurchaseLine[];
}

export interface EcommerceDeclarationLine extends EcommerceLine {
  lineNo: string;
  sku?: string;
  purchases: EcommercePurchaseGroup[];
}

export interface EcommerceReviewDetail {
  finance: {
    allowed: boolean;
    reason: string;
    supplement: boolean;
    token: string;
    approvedBy: string;
    approvedAt: string;
    note: string;
  };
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

export function approveEcommerceFinance(id: string, token: string, note: string) {
  return http<EcommerceReviewDetail>(
    `/review/ecommerce/declarations/${encodeURIComponent(id)}/approve`,
    "POST",
    { token, note },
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
