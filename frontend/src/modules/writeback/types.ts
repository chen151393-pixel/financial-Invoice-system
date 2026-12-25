import type { BusinessAvailability, BusinessLine, StepItem } from "../../shared/components/ui";

export interface TaskSummary {
  businessLine?: "trade" | "ecommerce";
  id: string;
  taskNo: string;
  invoiceId: string;
  invoiceNo: string;
  vendorName: string;
  parentOrders: { id: string; number: string }[];
  amount: string;
  state: string;
  stateLabel: string;
  reason: string;
  revision: number;
  historical: boolean;
  updatedAt: string;
  writeback: { allowed: boolean; reason: string };
}
export interface TaskList {
  businessLine?: BusinessLine;
  availability?: BusinessAvailability;
  items: TaskSummary[];
  total: number;
  page: number;
  pageSize: number;
  pages: number;
  counts: Record<"all" | WritebackGroup, number>;
  states: { state: string; label: string; group: WritebackGroup; count: number }[];
}
export type WritebackGroup = "pending" | "executing" | "applied" | "attention" | "stale";
export interface TaskQuery {
  businessLine?: BusinessLine;
  keyword: string;
  taskNo: string;
  invoiceNo: string;
  supplierName: string;
  parentOrderNo: string;
  state: string;
  group: WritebackGroup | "";
  page: number;
  pageSize: number;
}
export interface SourceAllocation {
  allocationId: string;
  orderNo: string;
  parentOrderNo: string;
  parentOrderId: string;
  amount: string;
}
export interface Bill {
  billId: string;
  billNumber: string;
  purchaseOrderId: string;
  subPurchaseOrderId: string;
  subsidiaryId: string;
  // 后端按审核快照与查询结果补的业务名称；取不到时为空串，页面不展示内部 ID
  purchaseOrderNo: string;
  subPurchaseOrderNo: string;
  subsidiaryName: string;
  currency: string;
  // 账单金额、已开票与剩余开票金额，均为查询 NS 时的后端字符串
  totalInvoiceAmount: string;
  receivedInvoiceAmount: string;
  availableInvoiceAmount: string;
  issues: string[];
}
export interface SourceOrder {
  mabangId?: string;
  subPurchaseOrderId: string;
  orderNo: string;
  parentOrderNo: string;
  parentOrderId: string;
  amount: string;
  lineCount: number;
  eligibleBillIds: string[];
  allocations: { allocationId: string; purchaseLineId: string; amount: string }[];
}
export interface OrderTarget {
  subPurchaseOrderId: string;
  billId: string;
}
export interface TargetLine {
  allocationId: string;
  billId: string;
  amount: string;
}
export interface BillSplit {
  orderKey: string;
  billId: string;
  amount: string;
}
export interface AllocationProgress {
  allowed: boolean;
  reason: string;
  groups: {
    orderKey: string;
    parentOrderNo: string;
    amount: string;
    automaticBillId: string | null;
    assigned: string;
    remaining: string;
    status: string;
    reason: string;
  }[];
}

export interface Plan {
  allocations?: TargetLine[];
  billSplits?: BillSplit[];
  orders: (OrderTarget & { orderNo: string; parentOrderNo?: string; billNumber: string; amount: string })[];
  evidence: string;
  confirmedBy: string;
  // 确认人的飞书人员姓名，由后端按操作者标识查得；查不到时为原标识
  confirmedByName?: string;
  confirmedAt: string;
}
export interface BillAmounts {
  billed: string;
  remaining: string;
}
export interface BillUsageLine {
  billId: string;
  billNumber: string;
  purchaseOrderNo: string;
  subsidiaryName: string;
  total: string;
  amount: string;
  before: BillAmounts;
  after: BillAmounts;
  // 结果待核实时为空串，页面显示“待核实”，不推断 NS 现值
  current: BillAmounts;
  beforePercent: string;
  amountPercent: string;
  consistent: boolean;
  detailsTotal: string;
  difference: string;
  result: "pending" | "executing" | "not_written" | "updated" | "not_updated" | "unknown";
  resultLabel: string;
}
export interface WriteCheckResult {
  passed: boolean;
  summary: string;
  items: { key: string; label: string; passed: boolean; reason: string }[];
}
export interface TaskDetail extends TaskSummary {
  invoice?: { invoice_date?: string | null };
  // 已计入本次金额的票面尾差与匹配时的审核说明
  tail?: { amount: string; note: string } | null;
  // 进度、开票金额与核对结论均由后端给出，页面不计算
  steps: StepItem[];
  billUsage: BillUsageLine[];
  checks: WriteCheckResult | null;
  allocations: SourceAllocation[];
  orders: SourceOrder[];
  allocationProgress?: AllocationProgress | null;
  candidates: {
    queryId: string;
    readCompletedAt: string;
    registrationCheck?: {
      invoiceNumber: string;
      records: { id: string; number: string; date: string }[];
    } | null;
    purchaseOrders: { id: string; number?: string; reason: string; bills: Bill[] }[];
  } | null;
  plan: Plan | null;
  request: WriteRequest | null;
  actions: {
    refresh: boolean;
    confirm: boolean;
    confirmPreview: boolean;
    execute: boolean;
    // 账单补写：部分写入且已建 NS 发票记录、写入开关与白名单满足时可用
    repair?: boolean;
    resolve: boolean;
    markNotWritten: boolean;
  };
  repair?: { allowed: boolean; reason: string };
  querying: boolean;
  // actorName：操作者的飞书人员姓名（system 为“系统”）；查不到时为原标识
  audit: {
    action: string;
    actor: string;
    actorName?: string;
    detail: { reason?: string; evidence?: string };
    at: string;
  }[];
}
export interface PreviewLine {
  billId: string;
  billNumber: string;
  purchaseOrderId: string;
  purchaseOrderNo: string;
  before: string;
  amount: string;
  after: string;
  available: string;
  detailsTotal: string;
  difference: string;
  consistent: boolean;
}
export interface WriteRequest {
  requestId: string;
  state: string;
  invoice: { number: string; date: string; amount: string };
  preview: PreviewLine[];
  needsConfirmation: boolean;
  confirmedBy: string | null;
  confirmedByName?: string;
  confirmedAt: string | null;
  nsRecordId: string | null;
  sentAt: string | null;
  finishedAt: string | null;
}
export interface ResolveBody {
  revision: number;
  outcome: "applied" | "not_written";
  evidence: string;
  nsRecordId: string | null;
}
export interface InvoiceReadiness {
  ready: boolean;
  reason: string;
  task: TaskSummary | null;
}
export type ConfirmBody = {
  revision: number;
  requestId: string;
  confirmScope: true;
  evidence: string;
} & ({ orders: OrderTarget[] } | { billSplits: BillSplit[] });
