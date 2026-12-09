import { paths, type View } from "./paths";

export type ProcurementDemoPanel = "customs" | "followup" | "recovery" | "suppliers" | "writeback";

// 独立示例页与正式页面的权限代码一致，菜单跳转不离开示例工作区。
export const procurementDemoPanels: readonly {
  key: ProcurementDemoPanel;
  label: string;
  view: View;
  path: string;
}[] = [
  { key: "customs", label: "报关单比对", view: "customs-match", path: paths.customsWorkspaceDemo },
  { key: "followup", label: "开票跟进", view: "invoice-followup", path: paths.procurementFollowupDemo },
  { key: "recovery", label: "应收看板", view: "invoice-recovery", path: paths.procurementRecoveryDemo },
  {
    key: "suppliers",
    label: "供应商分工与开票群",
    view: "supplier-profiles",
    path: paths.procurementSuppliersDemo,
  },
  { key: "writeback", label: "NS 回写", view: "writeback", path: paths.procurementWritebackDemo },
];

export function procurementDemoPath(panel: ProcurementDemoPanel, businessLine: "trade" | "ecommerce") {
  const destination = procurementDemoPanels.find((item) => item.key === panel)!;
  return `${destination.path}?${new URLSearchParams({ businessLine })}`;
}

export function procurementDemoPanel(pathname: string) {
  return procurementDemoPanels.find((item) => item.path === pathname) ?? procurementDemoPanels[0];
}

export function legacyProcurementDemoPanel(value: string | null): ProcurementDemoPanel | undefined {
  return procurementDemoPanels.find((item) => item.key === value)?.key;
}
