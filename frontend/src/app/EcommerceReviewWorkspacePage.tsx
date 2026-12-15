import { EcommerceReviewPage } from "../modules/review/pages/EcommerceReviewPage";
import { ReviewContractButton } from "../modules/task/components/EcommerceContracts";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";
import { useReviewLinks } from "./useReviewLinks";

export default function EcommerceReviewWorkspacePage() {
  const navigateView = useViewNavigate();
  const links = useReviewLinks();
  return (
    <AppFrame
      groups={navigation}
      activeId="ecommerce-finance"
      onNavigate={navigateView}
      title="电商财务核对"
      description="按物流报关项核对海关审核后生成的子采购合同及其采购来源。"
      meta={[{ label: "数据来源", value: "物流系统 · 电商子采购" }]}
    >
      <EcommerceReviewPage contractButton={links.task ? ReviewContractButton : undefined} />
    </AppFrame>
  );
}
