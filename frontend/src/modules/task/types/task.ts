// 与后端 task 模块 VO 一致；金额、数量为十进制字符串，前端不重算。
export interface Capability {
  allowed: boolean;
  reason: string;
}

export type TaskStatus =
  | "documents_pending"
  | "notify_pending"
  | "awaiting_invoice"
  | "partially_received"
  | "documents_incomplete"
  | "completed"
  | "superseded";

export interface TaskSummary {
  businessLine?: "trade" | "ecommerce";
  id: string;
  account: string;
  recordNumber: string;
  declarationNumber?: string;
  containerNo?: string;
  supplier: string;
  company: string;
  currency: string;
  status: TaskStatus;
  statusLabel: string;
  stage?: string;
  stageLabel?: string;
  reason: string;
  createdAt: string;
  reviewRevision: number;
  predecessorTaskIds: string[];
  orderNumbers: string[];
  lineCount: number;
  expectedAmount: string | null;
  receivedAmount?: string | null;
  // 兼容尚未更新的任务查询服务；缺失字段只展示待获取，不在前端补算。
  outstandingAmount?: string | null;
  receiptPercent?: string | null;
  receiptBarPercent?: string | null;
  followupEmployee?: string;
  purchaseOwner?: string | null;
  lastContactAt?: string | null;
  waitingLabel?: string;
}
// 六个流程节点；key 与详情页分区、开票跟进的节点一致
export type TaskStepKey = "review" | "documents" | "notification" | "invoices" | "comparison" | "completion";
export interface TaskStep {
  key: TaskStepKey;
  label: string;
  description: string;
  // skipped：后续事实已发生而本节点未发生（如“未通知即收票”），流程不停留在此
  state: "done" | "current" | "waiting" | "skipped";
}
// 业务状态（按报关单下最慢的任务归类）；空为不限
export type TaskStage = "" | "notify" | "invoicing" | "documents" | "completed";
export const stageLabels: Record<Exclude<TaskStage, "">, string> = {
  notify: "待通知开票",
  invoicing: "待核票",
  documents: "资料已回",
  completed: "开票完成",
};
export interface TaskLine {
  taskId?: string;
  purchaseBasisId: string | null;
  ledgerSha256: string | null;
  requiresReview: boolean;
  pendingQuantity: string;
  pendingAmount: string;
  close: Capability;
  id: string;
  order: string;
  name: string;
  specification: string;
  quantity: string;
  unit: string;
  amount: string;
  currency: string;
  receivedQuantity: string;
  receivedAmount: string;
  status: "open" | "partial" | "received" | "superseded";
  statusLabel: string;
}

export interface TaskDocument {
  taskId?: string;
  recordNumber?: string;
  declarationNumber?: string;
  orderId: string;
  orderNumber: string;
  status: "pending" | "failed" | "ready";
  environment: string;
  nsId: string;
  filename: string;
  sha256: string;
  downloadedAt: string | null;
  archivePath: string | null;
  archivedAt: string | null;
  error: string;
  prepare: Capability;
}

export interface TaskEvent {
  at: string;
  actor: string;
  label: string;
  reason: string;
}

export interface TaskHistoryRecord {
  id: string;
  sequence: number;
  kind: "event" | "document";
  at: string;
  label: string;
  actor: string;
  actorName: string;
  reason: string;
  environment: string;
  nsId: string;
  archivedAt: string | null;
  archivePath: string | null;
  sha256: string;
}

// 报关资料：报关单、销售合同、发票按报关单各一份，由 NS 下载；每类可单独重试。
export type DeclarationDocumentType = "customs_declaration" | "sales_contract" | "invoice";
export interface DeclarationDocument {
  taskId?: string;
  recordNumber?: string;
  type: DeclarationDocumentType;
  label: string;
  status: "unregistered" | "pending" | "archived" | "failed";
  statusLabel: string;
  files: { filename: string; path: string }[];
  error: string;
  attempts: number;
  archivedAt: string | null;
  retry: Capability;
}
export interface SignedContract {
  taskId: string;
  contractId: string | null;
  revoke: Capability;
  orderId: string;
  orderNumber: string;
  uploaded: boolean;
  filename: string;
  archivePath: string | null;
  uploadedAt: string | null;
  uploadedBy: string;
}
// 资料齐全情况由后端判断；子采购合同、报关单、销售合同、发票、回签合同全部到齐才算齐全。
export interface TaskCompletion {
  ready: boolean;
  missing: string[];
  // 需补传但不影响自动完结的资料；旧版接口不返回。
  reminders?: string[];
  reason: string;
}
export interface ContractSource {
  id: string;
  lineNo: string;
  packingLineId: string;
  purchaseOrderNo: string;
  sku: string;
  quantity: string;
  unit: string;
  unitPrice: string;
  amount: string;
}

export interface ContractPreview {
  hasStamp?: boolean;
  filename: string;
  sha256: string;
  rows: { text: string; rowSpan: number; colSpan: number }[][];
  // 取自同一份 Excel 的印章；row/cell 为 rows 中的位置，其余单位为像素。
  stamp?: {
    image: string;
    row: number;
    cell: number;
    left: number;
    top: number;
    width: number;
    height: number;
  } | null;
}

export interface EcommerceContractRow {
  orderId?: string;
  sources?: ContractSource[];
  id: string;
  orderNumber: string;
  filename?: string;
  name: string;
  unit: string;
  quantity: string;
  unitPrice: string;
  amount: string;
}

export interface TaskDetail {
  contractAccess?: Capability | null;
  contractRows?: EcommerceContractRow[];
  invoiceFiles?: import("./invoice-file").TaskInvoiceFiles | null;
  grouped?: boolean;
  memberTasks?: TaskSummary[];
  reviewRows?: TaskReviewRow[];
  declarationRows?: TaskDeclarationRow[];
  preparation?: TaskPreparation | null;
  scopeRevision?: string;
  notificationTaskId?: string;
  task: TaskSummary;
  lines: TaskLine[];
  reasons: string[];
  sourceStatus: "current" | "superseded";
  sourceMessage: string;
  prepare: Capability;
  notify: Capability;
  compare: Capability;
  steps: TaskStep[];
  documents: TaskDocument[];
  notificationDocuments?: TaskDocument[] | null;
  declarationDocuments: DeclarationDocument[];
  signedContracts: SignedContract[];
  completion: TaskCompletion | null;
  downloadEnvironment: string;
  notification: TaskNotification;
  events: TaskEvent[];
  history: TaskHistoryRecord[];
}

export interface TaskReviewRow {
  taskId: string;
  recordNumber: string;
  declarationNumber: string;
  reviewRevision: number;
  customsStatusLabel: string;
  financeStatusLabel: string;
  orderCount: number;
}
export interface TaskDeclarationRow {
  taskId: string;
  recordNumber: string;
  declarationNumber: string;
  customs: DeclarationDocument | null;
  sales: DeclarationDocument | null;
  invoice: DeclarationDocument | null;
}
export interface TaskPreparation {
  contractCount: number;
  archivedCount: number;
  contractsReady: boolean;
  contractSummary: string;
  declarationCount: number;
  signedPendingCount: number;
  signedSummary: string;
  note: string;
}

export interface NotificationDraft {
  revision: number;
  groupName: string;
  employee: string;
  message: string;
}
export interface NotificationRecord {
  revision: number;
  sentAt: string;
  note: string;
  confirmed: boolean;
}
export interface NotificationEvent {
  taskId?: string;
  recordNumber?: string;
  channel: string;
  revision: number;
  actor: string;
  at: string;
  groupName: string;
  employee: string;
  message: string;
  sentAt: string | null;
  recordedBy: string;
  note: string;
  attachments: string[];
}
export interface TaskNotification extends NotificationDraft {
  scopeReason?: string;
  taskIds?: string[];
  attachments?: string[];
  supplierGroup: {
    groupName: string;
    chatId: string;
    employee: string;
    userid: string;
    revision: number;
  } | null;
  groupConfigReason: string;
  defaultMessage: string;
  statusLabel: string;
  edit: Capability;
  record: Capability;
  send: Capability;
  history: NotificationEvent[];
}

export type ClosureRequest = {
  requestId: string;
  purchaseBasisId: string;
  ledgerSha256: string;
  reason: string;
};
