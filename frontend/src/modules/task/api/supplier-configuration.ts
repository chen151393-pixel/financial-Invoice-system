import { http } from "../../../shared/api/http";
import type {
  ConfigurationChange,
  ConfigurationDetail,
  ConfigurationPreview,
} from "../types/supplier-configuration";

const root = "/task/supplier-configurations";
export const getSupplierConfiguration = (id: string, businessLine: string, signal?: AbortSignal) =>
  http<ConfigurationDetail>(
    `${root}/${encodeURIComponent(id)}?${new URLSearchParams({ businessLine })}`,
    "GET",
    undefined,
    signal,
  );
export const previewSupplierConfiguration = (body: ConfigurationChange) =>
  http<ConfigurationPreview>(`${root}/preview`, "POST", body);
export const saveSupplierConfiguration = (body: ConfigurationChange, previewToken: string) =>
  http<{ supplierId: number; savedOwners: number; message: string }>(`${root}/save`, "POST", {
    ...body,
    previewToken,
  });
