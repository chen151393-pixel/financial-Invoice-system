import { http } from "../../../shared/api/http";

export interface SupplierMasterDraft {
  supplierId?: number;
  name: string;
  revision: number;
}

export const saveSupplierMaster = (draft: SupplierMasterDraft, businessLine: "trade" | "ecommerce") =>
  http<{ supplierId: number; name: string; revision: number; businessLine: "trade" | "ecommerce" }>(
    `/source/suppliers/${businessLine}/save`,
    "POST",
    draft,
  );

export const saveEcommerceSupplier = (draft: SupplierMasterDraft) => saveSupplierMaster(draft, "ecommerce");
