export interface OwnerVersion {
  id: string;
  memberId: string;
  memberName: string;
  effectiveDate: string;
  revision: number;
  reason: string;
  actor: string;
  createdAt: string;
  purchaseTitle?: string | null;
  enabled?: boolean;
}
export interface OwnerPair {
  supplierId: number;
  revision: number;
  purchaseTitle?: string | null;
}
export interface OwnerItem extends OwnerPair {
  businessLine?: "trade" | "ecommerce";
  supplierName: string;
  nsInternalId: string;
  account: string;
  groupBound: boolean;
  current: OwnerVersion | null;
  scheduled: OwnerVersion[];
  status: string;
}
export interface OwnerOption {
  id: number;
  name: string;
  account: string;
}
export interface OwnerOptions {
  businessLine?: "trade" | "ecommerce";
  transfer?: { allowed: boolean; reason: string };
  suppliers: OwnerOption[];
  members: OwnerOption[];
  today: string;
}
export interface OwnerChange {
  businessLine?: "trade" | "ecommerce";
  items: OwnerPair[];
  memberId: number;
  effectiveDate: string;
  reason: string;
  transferOpenTasks: boolean;
}
export interface OwnerImpact {
  pairCount: number;
  openTaskCount: number;
  transferAllowed: boolean;
  transferReason: string;
  memberName: string;
  effectiveDate: string;
  previewToken: string;
}
