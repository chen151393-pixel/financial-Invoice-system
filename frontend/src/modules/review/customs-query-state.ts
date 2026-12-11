import type { CustomsFilter, CustomsReceiptQuery, CustomsSearch } from "./customs-types";

const searchKeys = [
  "titleId",
  "contractNo",
  "declarationNo",
  "name",
  "consignee",
  "exportFrom",
  "exportTo",
  "difference",
] as const;
const statuses: readonly CustomsFilter[] = ["all", "matched", "different", "ns_missing", "approved"];

/** URL 只承载查询 UI 状态；合法业务条件和分页仍由后端校验。 */
export function customsQueryFromParams(params: URLSearchParams): CustomsReceiptQuery {
  const status = params.get("status") as CustomsFilter | null;
  const businessLine = params.get("businessLine") as "all" | "trade" | "ecommerce" | null;
  return {
    titleId: params.get("titleId") || "",
    contractNo: params.get("contractNo") || "",
    declarationNo: params.get("declarationNo") || params.get("exactDeclarationNo") || "",
    exactDeclarationNo: params.get("exactDeclarationNo") || "",
    name: params.get("name") || "",
    consignee: params.get("consignee") || "",
    exportFrom: params.get("exportFrom") || "",
    exportTo: params.get("exportTo") || "",
    difference: (params.get("difference") || "") as CustomsSearch["difference"],
    status: status && statuses.includes(status) ? status : "all",
    businessLine:
      businessLine === "trade" || businessLine === "ecommerce" || businessLine === "all"
        ? businessLine
        : "all",
    page: 1,
    pageSize: 20,
  };
}

export function customsSearchParams(
  current: URLSearchParams,
  criteria: CustomsSearch,
  status: CustomsFilter,
) {
  const next = new URLSearchParams(current);
  for (const key of searchKeys) {
    if (criteria[key]) next.set(key, criteria[key]);
    else next.delete(key);
  }
  if (criteria.declarationNo !== next.get("exactDeclarationNo")) next.delete("exactDeclarationNo");
  if (status !== "all") next.set("status", status);
  else next.delete("status");
  return next;
}
