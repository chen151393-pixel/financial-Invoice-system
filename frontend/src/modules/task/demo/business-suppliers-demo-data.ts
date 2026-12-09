export type SupplierDemoLine = "trade" | "ecommerce";

export interface SupplierExample {
  id: string;
  businessLine: SupplierDemoLine;
  supplierId: string;
  supplier: string;
  company: string;
  ownerId: string;
  groupId: string;
  notifyEnabled: boolean;
  effectiveDate: string;
}

export interface SupplierDemoDraft {
  ownerId: string;
  groupId: string;
  notifyEnabled: boolean;
}

export const demoPurchasers = [
  { id: "demo-member-zhang", name: "张采购（示例）" },
  { id: "demo-member-chen", name: "陈采购（示例）" },
  { id: "demo-member-li", name: "李采购（示例）" },
  { id: "demo-member-zhao", name: "赵采购（示例）" },
  { id: "demo-member-lin", name: "林采购（示例）" },
] as const;

export const demoWecomGroups = [
  { id: "DEMO-CHAT-HEMU-TRADE", name: "禾木家居 · 外贸开票群", businessLine: "trade" },
  { id: "DEMO-CHAT-HEMU-EC", name: "禾木家居 · 电商开票群", businessLine: "ecommerce" },
  { id: "DEMO-CHAT-ZHIXIA-EC", name: "知夏日用 · 电商开票群", businessLine: "ecommerce" },
] as const;

const hemu = {
  supplierId: "demo-hemu",
  supplier: "禾木家居用品有限公司",
  notifyEnabled: true,
  effectiveDate: "2026-12-01",
};

// 本文件只保存虚构样例；人员 ID 和群 ID 不对应任何真实账号。
export const supplierExamples: Record<SupplierDemoLine, readonly SupplierExample[]> = {
  trade: [
    {
      ...hemu,
      id: "trade-a",
      businessLine: "trade",
      company: "澄川进出口有限公司",
      ownerId: "demo-member-zhang",
      groupId: "DEMO-CHAT-HEMU-TRADE",
    },
    {
      ...hemu,
      id: "trade-b",
      businessLine: "trade",
      company: "远舟贸易有限公司",
      ownerId: "demo-member-chen",
      groupId: "DEMO-CHAT-HEMU-TRADE",
    },
  ],
  ecommerce: [
    {
      ...hemu,
      id: "ecommerce-a",
      businessLine: "ecommerce",
      company: "澄川进出口有限公司",
      ownerId: "demo-member-li",
      groupId: "DEMO-CHAT-HEMU-EC",
    },
    {
      ...hemu,
      id: "ecommerce-b",
      businessLine: "ecommerce",
      company: "远舟贸易有限公司",
      ownerId: "demo-member-zhao",
      groupId: "DEMO-CHAT-HEMU-EC",
    },
    {
      id: "ecommerce-c",
      businessLine: "ecommerce",
      supplierId: "demo-zhixia",
      supplier: "知夏日用品有限公司",
      company: "澄川进出口有限公司",
      ownerId: "demo-member-lin",
      groupId: "",
      notifyEnabled: false,
      effectiveDate: "2026-12-03",
    },
  ],
};

export const purchaserName = (id: string) =>
  demoPurchasers.find((member) => member.id === id)?.name ?? "未指定";
export const groupName = (row: SupplierExample) =>
  demoWecomGroups.find((group) => group.id === row.groupId)?.name ??
  `尚未配置${row.businessLine === "ecommerce" ? "电商" : "外贸"}开票群`;

/** 只更新本页演练：供应商设置在同业务线共享，负责人只改当前抬头；不执行真实保存或通知。 */
export function applySupplierDemo(
  rows: readonly SupplierExample[],
  target: SupplierExample,
  draft: SupplierDemoDraft,
): SupplierExample[] {
  return rows.map((row) =>
    row.businessLine === target.businessLine && row.supplierId === target.supplierId
      ? {
          ...row,
          groupId: draft.groupId,
          notifyEnabled: draft.notifyEnabled,
          ownerId: row.id === target.id ? draft.ownerId : row.ownerId,
        }
      : row,
  );
}
