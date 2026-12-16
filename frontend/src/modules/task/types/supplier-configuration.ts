import type { SupplierProfile } from "./supplier-group";
import type { OwnerItem, OwnerOptions } from "./supplier-owner";

export interface ConfigurationOwner {
  memberId: number | null;
  revision: number;
  purchaseTitle?: string | null;
  effectiveDate: string;
  reason: string;
}

export interface ConfigurationChange {
  businessLine: "trade" | "ecommerce";
  supplierId: number;
  notifyEnabled: boolean;
  notifyRevision: number;
  chatId: string | null;
  groupRevision: number;
  ownerChanges: ConfigurationOwner[];
}

export interface ConfigurationDetail {
  profile: SupplierProfile;
  owners: OwnerItem[];
  options: OwnerOptions;
  manage: { allowed: boolean; reason: string };
}

export interface ConfigurationPreview {
  previewToken: string;
  supplierName: string;
  businessLine: string;
  notifyEnabled: boolean;
  groupName: string;
  groupEnabled: boolean;
  ownerChanges: {
    memberName: string;
    effectiveDate: string;
    purchaseTitle?: string | null;
    enabled?: boolean;
  }[];
  reason: string;
}
