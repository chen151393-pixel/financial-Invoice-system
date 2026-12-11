import { http } from "../../../shared/api/http";
import type {
  GroupBinding,
  GroupSave,
  SupplierProfileList,
  SupplierProfileQuery,
  SupplierGroupMatchQuery,
  SupplierNotify,
  WecomGroupPage,
  WecomGroupQuery,
} from "../types/supplier-group";

const root = "/task/supplier-groups";

export const saveSupplierGroup = (value: GroupSave) => http<GroupBinding>(`${root}/save`, "POST", value);

export const matchWecomGroups = (query: SupplierGroupMatchQuery, signal?: AbortSignal) =>
  http<WecomGroupPage>(`${root}/wecom/match`, "POST", query, signal);

export const queryWecomGroups = (query: WecomGroupQuery, signal?: AbortSignal) =>
  http<WecomGroupPage>(`${root}/wecom/query`, "POST", query, signal);

export const querySupplierProfiles = (query: SupplierProfileQuery, signal?: AbortSignal) =>
  http<SupplierProfileList>("/task/supplier-groups/profiles/query", "POST", query, signal);

// 带当前版本保存；他人已修改时后端返回冲突，页面刷新后重试。
export const saveSupplierNotify = (
  supplierId: string,
  enabled: boolean,
  revision: number,
  businessLine = "trade",
) => http<SupplierNotify>(`${root}/profiles/notify`, "POST", { supplierId, enabled, revision, businessLine });
