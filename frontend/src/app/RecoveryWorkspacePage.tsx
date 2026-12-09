import { RecoveryBoardPage } from "../modules/task/pages/RecoveryBoardPage";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";

export default function RecoveryWorkspacePage() {
  const navigateView = useViewNavigate();
  return (
    <AppFrame
      groups={navigation}
      activeId="invoice-recovery"
      onNavigate={navigateView}
      title="应收开票看板"
      description="按真实海关报关单的出口日期归入应收月份，生成任务后即纳入；本页只读"
      meta={[
        { label: "回收期限", value: "出口月份的次月底前" },
        { label: "已收回", value: "发票全部收齐" },
        { label: "采购员", value: "供应商当前负责人" },
      ]}
    >
      <RecoveryBoardPage />
    </AppFrame>
  );
}
