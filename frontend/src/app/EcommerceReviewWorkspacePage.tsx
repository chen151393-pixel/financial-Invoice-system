import { EcommerceReviewPage } from "../modules/review/pages/EcommerceReviewPage";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";

export default function EcommerceReviewWorkspacePage() {
  const navigateView = useViewNavigate();
  return (
    <AppFrame
      groups={navigation}
      activeId="ecommerce-finance"
      onNavigate={navigateView}
      title="电商财务核对"
      description="按物流报关项核对海关审核后生成的电商子采购行。"
      meta={[{ label: "数据来源", value: "物流系统 · 电商子采购" }]}
    >
      <EcommerceReviewPage />
    </AppFrame>
  );
}
