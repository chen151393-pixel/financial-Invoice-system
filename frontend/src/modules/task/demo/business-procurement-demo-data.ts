import type { StepItem } from "../../../shared/components/ui";
import type { SupplierDemoLine } from "./business-suppliers-demo-data";

export interface ProcurementDemoItem {
  id: string;
  supplier: string;
  company: string;
  owner: string;
  reference: string;
  declaration: string;
  status: string;
  reason: string;
  expected: string | null;
  outstanding: string | null;
  collected: boolean;
  group: string;
  notifyEnabled: boolean;
  steps: readonly StepItem[];
}

const ecommerceSteps: readonly StepItem[] = [
  { key: "declaration", label: "报关线索", state: "done" },
  { key: "basis", label: "业务依据", state: "current" },
  { key: "notification", label: "通知开票", state: "waiting" },
  { key: "receipt", label: "收票与资料", state: "waiting" },
];
const tradeSteps: readonly StepItem[] = [
  { key: "review", label: "双审依据", state: "done" },
  { key: "documents", label: "合同资料", state: "done" },
  { key: "notification", label: "供应商通知", state: "done" },
  { key: "receipt", label: "收票比对", state: "current" },
];

// 固定虚构的布局样例，不由海关审核自动生成。电商供应商归属也是人工设定的示意。
export const procurementDemoItems: Record<SupplierDemoLine, readonly ProcurementDemoItem[]> = {
  ecommerce: [
    {
      id: "ec-clue-1",
      supplier: "禾木家居用品有限公司",
      company: "澄川进出口有限公司",
      owner: "李采购（示例）",
      reference: "EC-20261206-0083",
      declaration: "DEMO-EC-20261206003",
      status: "待明确开票依据",
      reason: "海关审核是预置示例；供应商归属、应开数量与金额仍需明确，本条不代表已生成开票任务。",
      expected: null,
      outstanding: null,
      collected: false,
      group: "禾木家居 · 电商开票群",
      notifyEnabled: true,
      steps: ecommerceSteps,
    },
    {
      id: "ec-clue-2",
      supplier: "知夏日用品有限公司",
      company: "远舟贸易有限公司",
      owner: "林采购（示例）",
      reference: "EC-20261206-0084",
      declaration: "DEMO-EC-20261206004",
      status: "等待海关回传",
      reason: "当前仅有电商来源报关数据，海关回传尚未到达；不推定应开票金额。",
      expected: null,
      outstanding: null,
      collected: false,
      group: "尚未配置电商开票群",
      notifyEnabled: false,
      steps: [
        { key: "declaration", label: "报关线索", state: "current" },
        ...ecommerceSteps.slice(1).map((step) => ({ ...step, state: "waiting" as const })),
      ],
    },
  ],
  trade: [
    {
      id: "trade-task-1",
      supplier: "禾木家居用品有限公司",
      company: "澄川进出口有限公司",
      owner: "张采购（示例）",
      reference: "CD-DEMO-0081",
      declaration: "DEMO-TR-20261206001",
      status: "待收齐发票",
      reason: "固定外贸任务样例；双审、合同和通知均为预置展示状态，不代表真实业务记录。",
      expected: "12,800.00 元",
      outstanding: "5,200.00 元",
      collected: false,
      group: "禾木家居 · 外贸开票群",
      notifyEnabled: true,
      steps: tradeSteps,
    },
    {
      id: "trade-task-2",
      supplier: "禾木家居用品有限公司",
      company: "远舟贸易有限公司",
      owner: "陈采购（示例）",
      reference: "CD-DEMO-0082",
      declaration: "DEMO-TR-20261206002",
      status: "发票已收齐（样例）",
      reason: "用于展示已收齐视图，所有金额与节点为虚构值。",
      expected: "7,600.00 元",
      outstanding: "0.00 元",
      collected: true,
      group: "禾木家居 · 外贸开票群",
      notifyEnabled: true,
      steps: tradeSteps.map((step) => ({ ...step, state: "done" as const })),
    },
  ],
};

export function filterProcurementDemo(line: SupplierDemoLine, keyword: string, owner = "") {
  const text = keyword.trim();
  return procurementDemoItems[line].filter(
    (row) =>
      (!owner || row.owner === owner) &&
      (!text || `${row.supplier} ${row.company} ${row.reference} ${row.declaration}`.includes(text)),
  );
}
