import type { SupplierProfile } from "./supplier-group";
import type { OwnerItem, OwnerOptions } from "./supplier-owner";

export interface ConfigurationOwner {
  companyId: number;
  memberId: number;
  revision: number;
  effectiveDate: string;
  reason: string;
}

export interface ConfigurationChange {
  companyId?: number;
  companyRevision?: number;
  inheritedRevision?: string | null;
  businessLine: "trade" | "ecommerce";
  supplierId: number;
  notifyEnabled: boolean;
  notifyRevision: number;
  chatId: string | null;
  groupRevision: number;
  ownerChanges: ConfigurationOwner[];
}

export interface ConfigurationDetail {
  companyId?: number | null;
  companyName?: string;
  companyRevision?: number;
  inheritedRevision?: string | null;
  inherited?: boolean;
  profile: SupplierProfile;
  owners: OwnerItem[];
  options: OwnerOptions;
  manage: { allowed: boolean; reason: string };
}

export interface ConfigurationPreview {
  companyName?: string;
  previewToken: string;
  supplierName: string;
  businessLine: string;
  notifyEnabled: boolean;
  groupName: string;
  groupEnabled: boolean;
  ownerChanges: { companyName: string; memberName: string; effectiveDate: string }[];
  reason: string;
}

export interface ConfigurationOwnerDraft {
  key: string;
  companyId: string;
  memberId: string;
  revision: number;
  existing?: OwnerItem;
}
