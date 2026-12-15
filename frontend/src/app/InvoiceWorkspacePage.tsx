import { InvoiceListPage } from "../modules/invoice/pages/InvoiceListPage";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";

export default function InvoiceWorkspacePage() {
  const navigateView = useViewNavigate();
  return (
    <AppFrame
      groups={navigation}
      activeId="invoices"
      onNavigate={navigateView}
      title="进项发票"
      description="财务共享发票池包含电商与外贸的全部原票，切换业务端不会筛选此页"
      meta={[{ label: "数据来源", value: "柠檬云账套 · Excel 导入" }]}
    >
      <InvoiceListPage />
    </AppFrame>
  );
}
