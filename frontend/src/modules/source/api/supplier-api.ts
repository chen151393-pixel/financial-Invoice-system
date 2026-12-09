import { http } from "../../../shared/api/http";

export interface SupplierMasterDraft {
  supplierId?: number;
  name: string;
  revision: number;
}

export const saveEcommerceSupplier = (draft: SupplierMasterDraft) =>
  http<{ supplierId: number; name: string; revision: number; businessLine: "ecommerce" }>(
    "/source/suppliers/ecommerce/save",
    "POST",
    draft,
  );
