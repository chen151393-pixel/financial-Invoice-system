import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter, Navigate, Outlet, useLocation } from "react-router";
import { SessionProvider } from "../modules/identity/SessionProvider";
import { RequirePage } from "../modules/identity/RequirePage";
import { useSession } from "../modules/identity/session-context";
import { RequireSession } from "../modules/identity/RequireSession";
import { identityRoutes } from "../modules/identity/routes";
import { SidebarExpansionProvider } from "../shared/components/Sidebar";
import { homePath, legacyPaths, paths, type View } from "./paths";
import { WorkspaceLoading } from "./WorkspaceLoading";
import { RouteErrorPage } from "./RouteErrorPage";
import { SupplierOwnersRedirect } from "./SupplierOwnersRedirect";

// 各页面按需加载；新增页面只在这里登记路由。
const WorkbenchWorkspacePage = lazy(() => import("./WorkbenchWorkspacePage"));
const ReviewWorkspacePage = lazy(() => import("./ReviewWorkspacePage"));
const EcommerceReviewWorkspacePage = lazy(() => import("./EcommerceReviewWorkspacePage"));
const CustomsMatchWorkspacePage = lazy(() => import("./CustomsMatchWorkspacePage"));
const CustomsDemoWorkspacePage = lazy(() => import("./CustomsDemoWorkspacePage"));
const SettlementWorkspacePage = lazy(() => import("./SettlementWorkspacePage"));
const SyncWorkspacePage = lazy(() => import("./SyncWorkspacePage"));
const SyncBatchWorkspacePage = lazy(() => import("./SyncBatchWorkspacePage"));
const SyncNsBatchWorkspacePage = lazy(() => import("./SyncNsBatchWorkspacePage"));
const InvoiceWorkspacePage = lazy(() => import("./InvoiceWorkspacePage"));
const InvoiceArchiveWorkspacePage = lazy(() => import("./InvoiceArchiveWorkspacePage"));
const MatchingWorkspacePage = lazy(() => import("./MatchingWorkspacePage"));
const TaskWorkspacePage = lazy(() => import("./TaskWorkspacePage"));
const RecoveryWorkspacePage = lazy(() => import("./RecoveryWorkspacePage"));
const WritebackWorkspacePage = lazy(() => import("./WritebackWorkspacePage"));
const RolePagesWorkspacePage = lazy(() => import("./RolePagesWorkspacePage"));
const AccessDeniedWorkspacePage = lazy(() => import("./AccessDeniedWorkspacePage"));
const AccessWorkspacePage = lazy(() => import("./AccessWorkspacePage"));
const ContractStampsWorkspacePage = lazy(() => import("./ContractStampsWorkspacePage"));
const TaskWorkflowDemoWorkspacePage = lazy(() => import("./TaskWorkflowDemoWorkspacePage"));
const ComponentPreviewPage = import.meta.env.DEV
  ? lazy(() => import("./ui-preview/ComponentPreviewPage"))
  : null;

function page(view: View, label: string, element: ReactNode) {
  return (
    <RequirePage view={view}>
      <Suspense fallback={<WorkspaceLoading view={view} label={label} />}>{element}</Suspense>
    </RequirePage>
  );
}
function HomeRedirect() {
  const { user } = useSession();
  return <Navigate to={homePath(user?.pages)} replace />;
}

function TaskBoardRedirect() {
  const { search, hash } = useLocation();
  return <Navigate to={`${paths.tasks}${search}${hash}`} replace />;
}

export const router = createBrowserRouter([
  ...(ComponentPreviewPage
    ? [
        {
          path: paths.uiKit,
          errorElement: <RouteErrorPage />,
          element: (
            <Suspense fallback={<p role="status">正在加载组件预览…</p>}>
              <ComponentPreviewPage />
            </Suspense>
          ),
        },
      ]
    : []),
  {
    errorElement: <RouteErrorPage />,
    element: (
      <SessionProvider>
        <Outlet />
      </SessionProvider>
    ),
    children: [
      ...identityRoutes,
      {
        element: (
          <SidebarExpansionProvider>
            <RequireSession />
          </SidebarExpansionProvider>
        ),
        children: [
          { path: paths.workbench, element: page("workbench", "总体工作台", <WorkbenchWorkspacePage />) },
          { path: paths.review, element: page("finance", "外贸财务核对", <ReviewWorkspacePage />) },
          {
            path: paths.reviewEcommerce,
            element: page("ecommerce-finance", "电商财务核对", <EcommerceReviewWorkspacePage />),
          },
          {
            path: paths.reviewCustoms,
            element: page("customs-match", "海关报关单比对", <CustomsMatchWorkspacePage />),
          },
          {
            path: paths.customsWorkspaceDemo,
            element: page("customs-match", "外贸与电商工作区示例", <CustomsDemoWorkspacePage />),
          },
          {
            path: paths.procurementFollowupDemo,
            element: page("invoice-followup", "开票跟进示例", <CustomsDemoWorkspacePage />),
          },
          {
            path: paths.procurementRecoveryDemo,
            element: page("invoice-recovery", "应收看板示例", <CustomsDemoWorkspacePage />),
          },
          {
            path: paths.procurementSuppliersDemo,
            element: page("supplier-profiles", "供应商配置示例", <CustomsDemoWorkspacePage />),
          },
          {
            path: paths.procurementWritebackDemo,
            element: page("writeback", "NS 回写示例", <CustomsDemoWorkspacePage />),
          },
          { path: paths.settlement, element: page("settlement", "结汇对账", <SettlementWorkspacePage />) },
          {
            path: paths.settlementOverview,
            element: page("settlement", "收汇总览", <SettlementWorkspacePage />),
          },
          {
            path: paths.settlementBank,
            element: page("settlement", "银行收汇明细", <SettlementWorkspacePage />),
          },
          {
            path: paths.settlementHk,
            element: page("settlement", "香港中转批次", <SettlementWorkspacePage />),
          },
          {
            path: paths.settlementHkRegister,
            element: page("settlement", "登记香港回款", <SettlementWorkspacePage />),
          },
          {
            path: `${paths.settlementHkBatches}/:batchId`,
            element: page("settlement", "香港批次资料", <SettlementWorkspacePage />),
          },
          {
            path: paths.settlementParties,
            element: page("settlement", "合同抬头", <SettlementWorkspacePage />),
          },
          {
            path: paths.settlementDirect,
            element: page("settlement", "直接收汇明细", <SettlementWorkspacePage />),
          },
          {
            path: paths.settlementDocumentMerge,
            element: page("settlement", "合并办理资料", <SettlementWorkspacePage />),
          },
          {
            path: `${paths.settlementDocumentGroups}/:groupId`,
            element: page("settlement", "直接收汇资料组", <SettlementWorkspacePage />),
          },
          { path: legacyPaths.finance, element: <Navigate to={paths.review} replace /> },
          { path: paths.tasks, element: page("invoice-followup", "开票跟进", <TaskWorkspacePage />) },
          {
            path: paths.invoiceRecovery,
            element: page("invoice-recovery", "应收开票看板", <RecoveryWorkspacePage />),
          },
          {
            path: paths.supplierOwners,
            element: page("supplier-profiles", "供应商档案", <SupplierOwnersRedirect />),
          },
          { path: legacyPaths.taskBoard, element: <TaskBoardRedirect /> },
          {
            path: paths.taskWorkflowDemo,
            element: page("invoice-followup", "开票跟进优化示例", <TaskWorkflowDemoWorkspacePage />),
          },
          {
            path: paths.supplierGroups,
            element: page("supplier-profiles", "供应商档案", <TaskWorkspacePage />),
          },
          {
            path: `${paths.supplierTasks}/:taskId`,
            element: page("invoice-followup", "供应商开票任务详情", <TaskWorkspacePage />),
          },
          {
            path: `${paths.tasks}/:taskId`,
            element: page("invoice-followup", "开票任务详情", <TaskWorkspacePage />),
          },
          // 旧链路的任务编号在新表中不存在，旧任务详情地址统一回到任务列表。
          { path: legacyPaths.taskSupplierGroups, element: <Navigate to={paths.supplierGroups} replace /> },
          { path: legacyPaths.supplierGroups, element: <Navigate to={paths.supplierGroups} replace /> },
          { path: `${legacyPaths.invoiceFollowup}/*`, element: <Navigate to={paths.tasks} replace /> },
          { path: legacyPaths.invoiceFollowup, element: <Navigate to={paths.tasks} replace /> },
          { path: paths.invoices, element: page("invoices", "进项发票", <InvoiceWorkspacePage />) },
          { path: paths.matching, element: page("match", "发票比对", <MatchingWorkspacePage />) },
          {
            path: paths.matchingArchives,
            element: page("match", "发票自动归档", <InvoiceArchiveWorkspacePage />),
          },
          {
            path: `${paths.matching}/:invoiceId`,
            element: page("match", "发票比对", <MatchingWorkspacePage />),
          },
          { path: paths.sync, element: page("sync", "数据同步", <SyncWorkspacePage />) },
          { path: paths.syncNs, element: page("sync", "数据同步", <SyncWorkspacePage />) },
          { path: paths.syncLemon, element: page("sync", "数据同步", <SyncWorkspacePage />) },
          { path: paths.syncLogistics, element: page("sync", "物流系统数据同步", <SyncWorkspacePage />) },
          {
            path: `${paths.syncBatches}/:requestId`,
            element: page("sync", "同步任务详情", <SyncBatchWorkspacePage />),
          },
          {
            path: `${paths.syncNsBatches}/:requestId`,
            element: page("sync", "NS 计划批次详情", <SyncNsBatchWorkspacePage />),
          },
          { path: paths.writeback, element: page("writeback", "NS 回写", <WritebackWorkspacePage />) },
          {
            path: `${paths.writeback}/:requestId`,
            element: page("writeback", "NS 回写", <WritebackWorkspacePage />),
          },
          { path: paths.access, element: page("access", "人员与权限", <AccessWorkspacePage />) },
          { path: paths.rolePages, element: page("access", "角色管理", <RolePagesWorkspacePage />) },
          {
            path: paths.contractStamps,
            element: page("access", "采购合同印章", <ContractStampsWorkspacePage />),
          },
          {
            path: paths.forbidden,
            element: (
              <Suspense fallback={<p role="status">正在加载权限提示…</p>}>
                <AccessDeniedWorkspacePage />
              </Suspense>
            ),
          },
          // 首页及未知地址优先进入总体工作台，未授权时使用其他可访问页面。
          { path: "*", element: <HomeRedirect /> },
        ],
      },
    ],
  },
]);
