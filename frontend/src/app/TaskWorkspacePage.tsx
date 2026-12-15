import { Link, useMatch, useParams, useSearchParams } from "react-router";
import { lazy, Suspense } from "react";
import { Skeleton } from "../shared/components/ui";
import { useSession } from "../modules/identity/session-context";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { paths } from "./paths";
import { SupplierOwnersRedirect } from "./SupplierOwnersRedirect";
import { useViewNavigate } from "./useViewNavigate";
import { saveSupplierMaster } from "../modules/source/api/supplier-api";
import type { SupplierMasterEditorProps } from "../modules/task/pages/SupplierGroupsPage";

const SupplierGroupsPage = lazy(() =>
  import("../modules/task/pages/SupplierGroupsPage").then((m) => ({ default: m.SupplierGroupsPage })),
);
const TaskBoardPage = lazy(() =>
  import("../modules/task/pages/TaskBoardPage").then((m) => ({ default: m.TaskBoardPage })),
);
const TaskDetailPage = lazy(() =>
  import("../modules/task/pages/TaskDetailPage").then((m) => ({ default: m.TaskDetailPage })),
);
const SupplierMasterEditor = lazy(() =>
  import("../modules/source/components/SupplierMasterEditor").then((m) => ({
    default: m.SupplierMasterEditor,
  })),
);
const InvoiceFileUploadAction = lazy(() => import("./InvoiceFileUploadAction"));
const SupplierCreationDialog = lazy(() =>
  import("../modules/task/components/SupplierCreationDialog").then((m) => ({
    default: m.SupplierCreationDialog,
  })),
);

export default function TaskWorkspacePage() {
  const { user } = useSession();
  const [params] = useSearchParams();
  const supplierScope =
    params.get("businessLine") === "ecommerce"
      ? "ecommerce"
      : params.get("businessLine") === "trade"
        ? "trade"
        : "all";
  const ownerPage = useMatch(paths.supplierOwners) !== null;
  const groupsPage = useMatch(paths.supplierGroups) !== null || ownerPage;
  const { taskId } = useParams();
  const supplierTask = useMatch(`${paths.supplierTasks}/:taskId`) !== null;
  const boardParams = new URLSearchParams(params);
  boardParams.delete("completed");
  const navigateView = useViewNavigate();
  return (
    <AppFrame
      groups={navigation}
      activeId={groupsPage ? "supplier-profiles" : "invoice-followup"}
      onNavigate={navigateView}
      title={groupsPage ? "供应商档案" : taskId ? "开票任务详情" : "开票跟进"}
      breadcrumb={
        taskId ? (
          <Link to={{ pathname: paths.tasks, search: boardParams.toString() }}>开票跟进</Link>
        ) : undefined
      }
      description={
        ownerPage
          ? "按业务归属、供应商与采购抬头维护负责人，保留人员变更历史"
          : groupsPage
            ? "维护当前业务端的供应商、采购负责人、企微开票群和通知设置"
            : taskId
              ? user?.activeLine === "ecommerce"
                ? "预览子采购合同、通知供应商、跟进收票和合同回签"
                : "按任务当前节点处理合同归档、通知供应商、收票与补资料"
              : user?.activeLine === "ecommerce"
                ? "合同随开票通知生成，按当前节点跟进通知、收票与回签"
                : "按任务当前节点跟进合同归档、通知供应商、收票与补资料，等待最久的任务排在最前"
      }
    >
      <Suspense fallback={<Skeleton rows={5} label="正在加载页面…" />}>
        {ownerPage ? (
          <SupplierOwnersRedirect />
        ) : groupsPage ? (
          <SupplierGroupsPage
            key={supplierScope}
            renderMasterEditor={(props: SupplierMasterEditorProps) =>
              props.initial ? (
                <SupplierMasterEditor
                  initial={props.initial}
                  businessLine={props.businessLine}
                  onClose={props.onClose}
                  onSaved={props.onSaved}
                />
              ) : (
                <SupplierCreationDialog {...props} createMaster={saveSupplierMaster} />
              )
            }
          />
        ) : taskId ? (
          <TaskDetailPage
            key={`${supplierTask}:${taskId}`}
            id={taskId}
            grouped={supplierTask}
            canMatch={user?.pages.includes("match")}
            renderInvoiceUpload={
              user?.canUseInvoicePool ? (options) => <InvoiceFileUploadAction {...options} /> : undefined
            }
          />
        ) : (
          <TaskBoardPage
            canReview={user?.pages.includes(user.activeLine === "ecommerce" ? "customs-match" : "finance")}
            renderInvoiceUpload={
              user?.canUseInvoicePool ? (options) => <InvoiceFileUploadAction {...options} /> : undefined
            }
          />
        )}
      </Suspense>
    </AppFrame>
  );
}
