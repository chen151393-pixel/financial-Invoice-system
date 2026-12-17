import { http } from "../../../shared/api/http";

export type LogisticsPlan = {
  revision: number;
  enabled: boolean;
  times: string[];
  lookbackDays: number | null;
  nextRunAt: string | null;
  pauseReason?: string | null;
};
export type LogisticsConfiguration = {
  plan: LogisticsPlan;
  pull: { allowed: boolean; reason: string };
  save: { allowed: boolean; reason: string };
  connectionLabel: string;
  protocol: string;
  cutover: LogisticsCutover | null;
};
export type LogisticsCutover = {
  required: boolean;
  confirmed: boolean;
  legacyCount: number;
  legacyDigest: string;
  reason: string;
  confirmation: { reviewedBy: string; reviewedAt: string; reference: string } | null;
};
export type LogisticsJob = {
  protocol: string;
  protocolLabel: string;
  requestId: string;
  containerNo: string;
  startDate: string | null;
  endDate: string | null;
  phase: string;
  statusLabel: string;
  triggerLabel: string;
  pages: number;
  read: number;
  result: {
    created: number;
    updated: number;
    missing: number;
    unchanged?: number;
    invoicingFailed?: number;
    invoicingIssues?: {
      pageNo: number;
      containerNo: string;
      declarationNo: string;
      customsTitle: string;
      omittedFields: number;
      unlocatedFields?: number;
      rows?: {
        rowNumber: number;
        sequence: string | null;
        productName: string | null;
        reasons: string[];
      }[];
    }[];
    omittedDeclarations?: number;
  } | null;
  error: string | null;
  createdAt: string;
  finishedAt: string | null;
};
export type LogisticsList<T> = { items: T[]; total: number; page: number; pageSize: number; pages: number };
export type LogisticsSource = {
  protocol: string;
  version_no: number | null;
  confirmed_at: string | null;
  published_at: string | null;
  id: number;
  external_id: string;
  version_id: string;
  container_no: string;
  declaration_no: string;
  customs_title: string;
  revision: number;
  is_active: boolean;
  review_required: boolean;
  review_reason: string | null;
};
export type LogisticsSnapshot = {
  versionId?: string;
  versionNo?: number;
  confirmedAt?: string;
  publishedAt?: string;
  importedAt?: string | null;
  priceEditedAt?: string | null;
  header: Record<string, string | null>;
  rows: {
    sequence: string | null;
    hsCode: string | null;
    declarationName: string | null;
    quantity: string | null;
    declarationUnit: string | null;
    unitPrice: string | null;
    totalAmount: string | null;
    currency: string | null;
  }[];
};
export type LogisticsSourceDetail = {
  declaration: LogisticsSource & { snapshot: LogisticsSnapshot };
  checks: {
    id: number;
    kind: "missing" | "restored" | "refreshed";
    version_id: string;
    job_id: number;
    created_at: string;
  }[];
  history: {
    revision: number;
    version_id: string;
    is_active: boolean;
    snapshot: LogisticsSnapshot;
    created_at: string;
  }[];
};
export const logisticsConfiguration = (signal?: AbortSignal) =>
  http<LogisticsConfiguration>("/sync/logistics/plan", "GET", undefined, signal);
export const saveLogisticsPlan = (plan: Pick<LogisticsPlan, "revision" | "enabled" | "times" | "lookbackDays">) =>
  http<LogisticsConfiguration>("/sync/logistics/plan", "PUT", plan);
export const confirmLogisticsCutover = (body: {
  requestId: string;
  legacyDigest: string;
  reviewed: boolean;
  reference: string;
}) => http<LogisticsCutover>("/sync/logistics/cutover/confirm", "POST", body);
export const startLogisticsJob = (requestId: string, containerNo: string, startDate: string, endDate: string) =>
  http<LogisticsJob>("/sync/logistics/jobs", "POST", {
    requestId, containerNo, limit: 20,
    ...(startDate || endDate ? { startDate, endDate } : {}),
  });
export const logisticsJobs = (page: number, signal?: AbortSignal) =>
  http<LogisticsList<LogisticsJob>>(`/sync/logistics/jobs?page=${page}`, "GET", undefined, signal);
export const logisticsJobDetail = (requestId: string, signal?: AbortSignal) =>
  http<LogisticsJob>(`/sync/logistics/jobs/${encodeURIComponent(requestId)}`, "GET", undefined, signal);
export const logisticsSources = (page: number, containerNo: string, signal?: AbortSignal) =>
  http<LogisticsList<LogisticsSource>>(
    `/source/logistics/declarations?page=${page}&containerNo=${encodeURIComponent(containerNo)}`,
    "GET",
    undefined,
    signal,
  );
export const logisticsSourceDetail = (id: number, signal?: AbortSignal) =>
  http<LogisticsSourceDetail>(`/source/logistics/declarations/${id}`, "GET", undefined, signal);
