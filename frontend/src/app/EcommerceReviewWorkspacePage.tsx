import { EcommerceReviewPage } from "../modules/review/pages/EcommerceReviewPage";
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
      description="海关审核通过后，逐项核对子采购合同行。整单财务审核通过后生成开票任务。"
      meta={[{ label: "数据来源", value: "物流系统 · 电商子采购" }]}
    >
      <EcommerceReviewPage links={links} />
    </AppFrame>
  );
}
