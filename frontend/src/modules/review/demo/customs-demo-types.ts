import type { Tone } from "../../../shared/components/ui";

export type BusinessLine = "trade" | "ecommerce";
export type DemoState = "ready" | "loading" | "empty" | "error";
export type MatchStatus = "matched" | "different" | "waiting_receipt" | "waiting_source";
export type DemoFilter = "all" | MatchStatus | "approved";

export interface ComparisonLine {
  id: string;
  source: string;
  item: string;
  specification: string;
  quantity: string;
  unit: string;
  amount: string;
  currency: string;
  isReceipt: boolean;
}

export interface CustomsDemoRecord {
  id: string;
  businessLine: BusinessLine;
  declarationNo: string;
  sourceNo: string;
  company: string;
  exportDate: string;
  consignee: string;
  itemCount: string;
  status: MatchStatus;
  statusLabel: string;
  tone: Tone;
  difference: string;
  approved: boolean;
  approvalLabel: string;
  reviewNote: string;
  sourceVersion: string;
  receiptVersion: string;
  sourceFile: string;
  lines: readonly ComparisonLine[];
}

export interface CustomsDemoQuery {
  businessLine: BusinessLine;
  keyword: string;
  company: string;
  status: DemoFilter;
  page: number;
  pageSize: number;
}
