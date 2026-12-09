export type BusinessLine = "trade" | "ecommerce";

export interface UserBusinessDetail {
  userId: number;
  name: string;
  revision: number;
  dutyType: "purchase" | "finance" | null;
  dutyLabel: string;
  businessLines: BusinessLine[];
  allowed: boolean;
  reason: string;
}
