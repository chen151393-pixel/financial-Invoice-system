import type { BusinessLine, ComparisonLine, CustomsDemoQuery, CustomsDemoRecord } from "./customs-demo-types";

const company = "澄川进出口有限公司";
const secondCompany = "远舟贸易有限公司";

// 数量、金额、差异和审核资格都是虚构的固定样例，不运行正式比对算法。
const quantityLines: readonly ComparisonLine[] = [
  {
    id: "source-1",
    source: "电商来源",
    item: "收纳袋",
    specification: "灰色 / M 号",
    quantity: "100",
    unit: "件",
    amount: "580.00",
    currency: "USD",
    isReceipt: false,
  },
  {
    id: "receipt-1",
    source: "海关回传",
    item: "收纳袋",
    specification: "灰色 / M 号",
    quantity: "98",
    unit: "件",
    amount: "580.00",
    currency: "USD",
    isReceipt: true,
  },
];
const matchingLines: readonly ComparisonLine[] = [
  {
    id: "source-2",
    source: "电商来源",
    item: "桌面置物架",
    specification: "白色 / 双层",
    quantity: "240",
    unit: "个",
    amount: "1920.00",
    currency: "USD",
    isReceipt: false,
  },
  {
    id: "receipt-2",
    source: "海关回传",
    item: "桌面置物架",
    specification: "白色 / 双层",
    quantity: "240",
    unit: "个",
    amount: "1920.00",
    currency: "USD",
    isReceipt: true,
  },
];

const base: Omit<CustomsDemoRecord, "id" | "declarationNo" | "sourceNo"> = {
  businessLine: "ecommerce",
  company,
  exportDate: "2026-12-06",
  consignee: "NORTH BAY HOME LTD.（示例）",
  itemCount: "1 项",
  status: "matched",
  statusLabel: "逐行一致",
  tone: "success",
  difference: "品名、单位、数量与同币种总价一致",
  approved: false,
  approvalLabel: "待审核",
  reviewNote: "当前两侧版本一致，可查看海关审核示例。",
  sourceVersion: "第 2 版",
  receiptVersion: "第 1 版",
  sourceFile: "海关回传_20261206_示例.xlsx",
  lines: matchingLines,
};

export const customsDemoRecords: readonly CustomsDemoRecord[] = [
  {
    ...base,
    id: "ec-1",
    declarationNo: "DEMO-EC-20261206001",
    sourceNo: "EC-20261206-0081",
    status: "different",
    statusLabel: "数量不一致",
    tone: "warning",
    difference: "来源 100 件，海关回传 98 件，相差 2 件",
    reviewNote: "请核实两侧申报数量；当前为差异样例，未执行审核。",
    lines: quantityLines,
  },
  { ...base, id: "ec-2", declarationNo: "DEMO-EC-20261206002", sourceNo: "EC-20261206-0082" },
  {
    ...base,
    id: "ec-3",
    declarationNo: "DEMO-EC-20261206003",
    sourceNo: "EC-20261206-0083",
    approved: true,
    approvalLabel: "已审核",
    reviewNote: "预置审核记录：示例审核员 · 2026-12-07 10:30。仅表示海关审核。",
  },
  {
    ...base,
    id: "ec-4",
    declarationNo: "DEMO-EC-20261206004",
    sourceNo: "EC-20261206-0084",
    company: secondCompany,
    status: "waiting_receipt",
    statusLabel: "待海关回传",
    tone: "info",
    difference: "已拉取来源报关单，尚未导入对应海关回传",
    reviewNote: "导入同号海关回传数据后再比对。",
    receiptVersion: "尚未导入",
    sourceFile: "—",
    lines: [matchingLines[0]],
  },
  {
    ...base,
    id: "ec-5",
    declarationNo: "DEMO-EC-20261206005",
    sourceNo: "—",
    status: "waiting_source",
    statusLabel: "待来源数据",
    tone: "neutral",
    difference: "已导入海关回传，尚未找到对应来源报关单",
    reviewNote: "请核实电商来源是否已拉取以及报关号是否一致。",
    sourceVersion: "尚未拉取",
    lines: [matchingLines[1]],
  },
  {
    ...base,
    id: "ec-6",
    declarationNo: "DEMO-EC-20261206006",
    sourceNo: "EC-20261206-0086",
    company: secondCompany,
    status: "different",
    statusLabel: "单位不一致",
    tone: "warning",
    difference: "来源单位为个，海关成交单位为套",
    reviewNote: "请核实成交单位；本页不自行换算。",
    lines: [
      { ...matchingLines[0], id: "source-6" },
      { ...matchingLines[1], id: "receipt-6", unit: "套" },
    ],
  },
  {
    ...base,
    id: "ec-7",
    declarationNo: "DEMO-EC-20261206007",
    sourceNo: "EC-20261206-0087",
    status: "different",
    statusLabel: "总价不一致",
    tone: "warning",
    difference: "同币种总价相差 20.00 USD",
    reviewNote: "请核实申报总价；本页不自动折算汇率。",
    lines: [
      { ...matchingLines[0], id: "source-7" },
      { ...matchingLines[1], id: "receipt-7", amount: "1900.00" },
    ],
  },
  {
    ...base,
    id: "trade-1",
    businessLine: "trade",
    declarationNo: "DEMO-TR-20261206001",
    sourceNo: "CD-DEMO-0081",
    approved: true,
    approvalLabel: "已审核",
    reviewNote: "外贸海关审核样例。财务核对与采购开票流程仍使用正式外贸入口。",
    lines: matchingLines.map((line) => ({ ...line, source: line.isReceipt ? "海关回传" : "NS 来源" })),
  },
  {
    ...base,
    id: "trade-2",
    businessLine: "trade",
    declarationNo: "DEMO-TR-20261206002",
    sourceNo: "CD-DEMO-0082",
    status: "different",
    statusLabel: "数量不一致",
    tone: "warning",
    difference: "来源 100 件，海关回传 98 件，相差 2 件",
    reviewNote: "请核实两侧申报数量；当前为外贸差异样例，未执行审核。",
    lines: quantityLines.map((line) => ({ ...line, source: line.isReceipt ? "海关回传" : "NS 来源" })),
  },
  {
    ...base,
    id: "trade-3",
    businessLine: "trade",
    declarationNo: "DEMO-TR-20261206003",
    sourceNo: "CD-DEMO-0083",
    status: "waiting_receipt",
    statusLabel: "待海关回传",
    tone: "info",
    difference: "尚未导入对应海关回传",
    reviewNote: "等待导入同号海关回传数据后再比对。",
    receiptVersion: "尚未导入",
    sourceFile: "—",
    lines: [{ ...matchingLines[0], source: "NS 来源" }],
  },
];

export const demoCompanies = [company, secondCompany] as const;
export const businessLineOptions: readonly { value: BusinessLine; label: string }[] = [
  { value: "trade", label: "外贸" },
  { value: "ecommerce", label: "电商" },
];

/** 只筛选隔离样例；正式页面不得导入此适配器。金额与比对结论始终直接读取样例。 */
export function queryCustomsDemo(query: CustomsDemoQuery) {
  const keyword = query.keyword.trim().toLowerCase();
  const scope = customsDemoRecords.filter(
    (row) =>
      row.businessLine === query.businessLine &&
      (!query.company || row.company === query.company) &&
      (!keyword || `${row.declarationNo} ${row.sourceNo} ${row.consignee}`.toLowerCase().includes(keyword)),
  );
  const counts = {
    all: scope.length,
    matched: scope.filter((row) => row.status === "matched").length,
    different: scope.filter((row) => row.status === "different").length,
    waiting_receipt: scope.filter((row) => row.status === "waiting_receipt").length,
    waiting_source: scope.filter((row) => row.status === "waiting_source").length,
    approved: scope.filter((row) => row.approved).length,
  };
  const filtered = scope.filter(
    (row) =>
      query.status === "all" || (query.status === "approved" ? row.approved : row.status === query.status),
  );
  const pages = Math.max(1, Math.ceil(filtered.length / query.pageSize));
  const page = Math.min(Math.max(query.page, 1), pages);
  return {
    counts,
    page,
    pages,
    total: filtered.length,
    items: filtered.slice((page - 1) * query.pageSize, page * query.pageSize),
  };
}
