import { useLocation } from "react-router";
import { CustomsMatchPage } from "../modules/review/pages/CustomsMatchPage";
import { useSession } from "../modules/identity/session-context";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";
import { useReviewLinks } from "./useReviewLinks";

export default function CustomsMatchWorkspacePage() {
  const { user } = useSession();
  const navigateView = useViewNavigate();
  const links = useReviewLinks();
  const { search } = useLocation();
  return (
    <AppFrame
      groups={navigation}
      activeId="customs-match"
      onNavigate={navigateView}
      title="海关报关单比对"
      description={
        user?.activeLine === "ecommerce"
          ? "按物流报关资料核对回执，海关审核通过后生成子采购单和开票任务。"
          : "按 NS 报关资料核对回执，财务和海关审核均通过后生成开票任务。"
      }
      meta={[
        {
          label: "数据来源",
          value: user?.activeLine === "ecommerce" ? "物流系统 · 海关回执" : "NS · 海关回执",
        },
      ]}
    >
      <CustomsMatchPage canImport={user?.canImportCustoms} key={search} links={links} />
    </AppFrame>
  );
}
