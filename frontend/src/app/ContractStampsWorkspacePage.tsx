import { AccessTabs } from "../modules/identity/components/AccessTabs";
import { ContractStampsPage } from "../modules/source/pages/ContractStampsPage";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";
import { AppFrame } from "./WorkspaceFrame";

export default function ContractStampsWorkspacePage() {
  const navigate = useViewNavigate();
  return (
    <AppFrame
      groups={navigation}
      activeId="access"
      onNavigate={navigate}
      title="采购合同印章"
      description="按采购合同的需方全称维护印章"
    >
      <AccessTabs value="stamps" />
      <ContractStampsPage />
    </AppFrame>
  );
}
