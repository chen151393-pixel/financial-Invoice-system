import { useLocation } from "react-router";
import { CustomsMatchPage } from "../modules/review/pages/CustomsMatchPage";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";
import { useReviewLinks } from "./useReviewLinks";

export default function CustomsMatchWorkspacePage() {
  const navigateView = useViewNavigate();
  const links = useReviewLinks();
  const { search } = useLocation();
  return (
    <AppFrame
      groups={navigation}
      activeId="customs-match"
      onNavigate={navigateView}
      title="海关报关单比对"
      description="按抬头查询海关回执，识别 NS 与物流来源，查看出口合同号及比对状态。"
      meta={[{ label: "数据来源", value: "NS · 物流系统 · 海关回执导入" }]}
    >
      <CustomsMatchPage key={search} links={links} />
    </AppFrame>
  );
}
