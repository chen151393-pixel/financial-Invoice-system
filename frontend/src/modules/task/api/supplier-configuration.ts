import { http } from "../../../shared/api/http";
import type {
  ConfigurationChange,
  ConfigurationDetail,
  ConfigurationPreview,
} from "../types/supplier-configuration";

const root = "/task/supplier-configurations";
export const getSupplierConfiguration = (
  id: string,
  businessLine: string,
  signal?: AbortSignal,
  companyId?: number,
) =>
  http<ConfigurationDetail>(
    `${root}/${encodeURIComponent(id)}?${new URLSearchParams({ businessLine, ...(companyId !== undefined ? { companyId: String(companyId) } : {}) })}`,
    "GET",
    undefined,
    signal,
  ).then((detail) => {
    if (
      companyId !== undefined &&
      (detail.companyId !== companyId || typeof detail.companyRevision !== "number")
    )
      throw new Error("采购抬头配置接口尚未更新，请升级数据库并重启后端后重试");
    return detail;
  });
export const previewSupplierConfiguration = (body: ConfigurationChange) =>
  http<ConfigurationPreview>(`${root}/preview`, "POST", body);
export const saveSupplierConfiguration = (body: ConfigurationChange, previewToken: string) =>
  http<{ supplierId: number; savedOwners: number; message: string }>(`${root}/save`, "POST", {
    ...body,
    previewToken,
  });
