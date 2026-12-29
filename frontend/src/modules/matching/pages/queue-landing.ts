import type { QueueQuery } from "../types/matching";

/** 发票匹配状态列表按单个号码 / 名称部分匹配；多条用逗号分隔的条件只在审核队列中生效。 */
export const single = (value: string) => (/[,，\s]/.test(value.trim()) ? "" : value.trim());

/**
 * 查询后是否改为展示“未生成建议”：没有任何待审核发票，而同一条件下有未生成建议的发票。
 *
 * 张数均来自后端。多条号码 / 名称和建议类型不作用于匹配状态列表，此时两边范围不同，不切换。
 */
export function landsOnUnsuggested(
  query: Pick<QueueQuery, "anomaly" | "invoiceNo" | "supplierName" | "buyer" | "invoiceFrom" | "invoiceTo">,
  pending: number,
  unsuggested: number,
) {
  const texts = [query.invoiceNo, query.supplierName].filter((value) => value.trim());
  const searched = texts.length > 0 || Boolean(query.buyer || query.invoiceFrom || query.invoiceTo);
  const sameScope = query.anomaly === "all" && texts.every((value) => single(value));
  return searched && sameScope && pending === 0 && unsuggested > 0;
}
