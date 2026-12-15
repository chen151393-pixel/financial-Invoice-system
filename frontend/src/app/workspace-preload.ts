import type { SubView, View } from "./paths";

const settlementOverview = () =>
  Promise.all([
    import("./SettlementWorkspacePage"),
    import("../modules/settlement/pages/SettlementOverviewPage"),
  ]);

/** 只预热页面代码；不读取业务数据、不执行审核或启动同步。父页与子页并行下载。 */
export const workspaceLoaders: Record<View | SubView, () => Promise<unknown>> = {
  workbench: () => import("./WorkbenchWorkspacePage"),
  finance: () => import("./ReviewWorkspacePage"),
  "ecommerce-finance": () => import("./EcommerceReviewWorkspacePage"),
  "customs-match": () => import("./CustomsMatchWorkspacePage"),
  invoices: () => import("./InvoiceWorkspacePage"),
  match: () => import("./MatchingWorkspacePage"),
  sync: () => import("./SyncWorkspacePage"),
  "invoice-followup": () =>
    Promise.all([import("./TaskWorkspacePage"), import("../modules/task/pages/TaskBoardPage")]),
  "invoice-recovery": () => import("./RecoveryWorkspacePage"),
  "supplier-profiles": () =>
    Promise.all([import("./TaskWorkspacePage"), import("../modules/task/pages/SupplierGroupsPage")]),
  writeback: () => import("./WritebackWorkspacePage"),
  access: () => import("./AccessWorkspacePage"),
  settlement: settlementOverview,
  "settlement-overview": settlementOverview,
  "settlement-declarations": () =>
    Promise.all([
      import("./SettlementWorkspacePage"),
      import("../modules/settlement/pages/SettlementDeclarationsPage"),
    ]),
  "settlement-bank": () =>
    Promise.all([
      import("./SettlementWorkspacePage"),
      import("../modules/settlement/pages/SettlementBankReceiptsPage"),
    ]),
  "settlement-hk": () =>
    Promise.all([
      import("./SettlementWorkspacePage"),
      import("../modules/settlement/pages/SettlementHkTransitPage"),
    ]),
  "settlement-direct": () =>
    Promise.all([
      import("./SettlementWorkspacePage"),
      import("../modules/settlement/pages/SettlementLedgerPage"),
    ]),
  "settlement-parties": () =>
    Promise.all([
      import("./SettlementWorkspacePage"),
      import("../modules/settlement/pages/SettlementPartiesPage"),
    ]),
};

const pending = new Map<string, Promise<boolean>>();

export function prefetchWorkspace(view: string): Promise<boolean> {
  if (!Object.hasOwn(workspaceLoaders, view)) return Promise.resolve(false);
  const connection = (
    navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }
  ).connection;
  if (connection?.saveData || ["slow-2g", "2g"].includes(connection?.effectiveType ?? "")) {
    return Promise.resolve(false);
  }
  const previous = pending.get(view);
  if (previous) return previous;
  const request = Promise.resolve()
    .then(workspaceLoaders[view as View | SubView])
    .then(
      () => true,
      () => {
        // 预取失败不打断当前操作；下次意图可重试，实际导航仍使用路由自己的错误恢复。
        pending.delete(view);
        return false;
      },
    );
  pending.set(view, request);
  return request;
}
