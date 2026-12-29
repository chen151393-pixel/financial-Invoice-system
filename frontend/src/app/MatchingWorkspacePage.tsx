import { Link, Navigate, useParams, useSearchParams } from "react-router";
import { MatchingInvoicePage } from "../modules/matching/pages/MatchingInvoicePage";
import { MatchingQueuePage } from "../modules/matching/pages/MatchingQueuePage";
import { useSession } from "../modules/identity/session-context";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { matchingInvoicePath, paths } from "./paths";
import { useViewNavigate } from "./useViewNavigate";

export default function MatchingWorkspacePage() {
  const navigateView = useViewNavigate();
  const { invoiceId } = useParams();
  const [search] = useSearchParams();
  const { user } = useSession();
  // 旧地址 /matching?invoiceId=… 跳转到 /matching/…，保留一个版本后删除。
  const legacy = search.get("invoiceId");
  if (!invoiceId && legacy) return <Navigate to={matchingInvoicePath(legacy)} replace />;
  return (
    <AppFrame
      groups={navigation}
      activeId="match"
      onNavigate={navigateView}
      title={invoiceId ? "发票比对" : "比对审核队列"}
      description="财务共享比对范围包含电商与外贸采购明细，确认后会更新对应业务端的收票进度"
      breadcrumb={invoiceId ? <Link to={paths.matching}>比对审核队列</Link> : undefined}
    >
      {invoiceId ? (
        <MatchingInvoicePage key={invoiceId} invoiceId={invoiceId} />
      ) : (
        <MatchingQueuePage
          actions={
            // 仅决定入口是否展示，接口由后端校验系统管理员身份。
            user?.roles.some((role) => role.code === "admin") && (
              <Link className="ui-button ui-button--secondary" to={paths.matchingArchives}>
                自动归档处理
              </Link>
            )
          }
        />
      )}
    </AppFrame>
  );
}
