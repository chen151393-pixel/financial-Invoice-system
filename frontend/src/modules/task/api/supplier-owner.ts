import { http } from "../../../shared/api/http";
import type {
  OwnerChange,
  OwnerImpact,
  OwnerOptions,
  OwnerVersion,
  OwnerOption,
} from "../types/supplier-owner";

const root = "/task/supplier-owners";
export const searchOwnerMembers = (query: string, signal?: AbortSignal, businessLine = "trade") =>
  http<{ items: OwnerOption[] }>(
    `${root}/members?${new URLSearchParams({ query, businessLine })}`,
    "GET",
    undefined,
    signal,
  );
export const getOwnerOptions = (signal?: AbortSignal, businessLine = "trade") =>
  http<OwnerOptions>(
    businessLine === "trade" ? `${root}/options` : `${root}/options?businessLine=${businessLine}`,
    "GET",
    undefined,
    signal,
  );
export const previewOwnerChange = (value: OwnerChange) => http<OwnerImpact>(`${root}/preview`, "POST", value);
export const saveOwnerChange = (value: OwnerChange, previewToken: string) =>
  http<{ saved: number; transferredTasks: number }>(`${root}/save`, "POST", { ...value, previewToken });
export const getOwnerHistory = (
  supplierId: number,
  companyId: number,
  signal?: AbortSignal,
  businessLine = "trade",
) =>
  http<{ items: OwnerVersion[] }>(
    businessLine === "trade"
      ? `${root}/${supplierId}/${companyId}/history`
      : `${root}/${supplierId}/${companyId}/history?businessLine=${businessLine}`,
    "GET",
    undefined,
    signal,
  );
