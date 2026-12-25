import type { EcommerceReviewQuery, EcommerceReviewStatus } from "./ecommerce-review-api";

export const ecommerceReviewLabels: Record<EcommerceReviewStatus, string> = {
  all: "全部报关单",
  waiting_review: "待审核报关单",
  waiting_customs: "待海关审核",
  waiting_finance: "待财务审核",
  finance_supplement: "历史单审待补审",
  anomaly: "异常报关单",
  unit_mismatch: "单位不一致",
  auto: "可自动审核通过",
  customs_approved: "海关审核通过",
  finance_approved: "财务审核通过",
  approved_this_month: "本月审核通过",
  generated: "已生成子采购",
  pending: "未生成子采购",
  task_created: "已生成开票任务",
};

export function ecommerceReviewStatus(value: string | null): EcommerceReviewStatus {
  return value && Object.hasOwn(ecommerceReviewLabels, value) ? (value as EcommerceReviewStatus) : "all";
}

export function readEcommerceFilters(params: URLSearchParams): EcommerceReviewQuery {
  const page = Number(params.get("page"));
  const pageSize = Number(params.get("pageSize"));
  return {
    supplierName: params.get("supplierName") || "",
    declarantName: params.get("declarantName") || "",
    documentNo: params.get("documentNo") || "",
    containerNo: params.get("containerNo") || "",
    createdFrom: params.get("createdFrom") || "",
    createdTo: params.get("createdTo") || "",
    status: ecommerceReviewStatus(params.get("status")),
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
    pageSize: pageSize === 10 || pageSize === 50 ? pageSize : 20,
  };
}
