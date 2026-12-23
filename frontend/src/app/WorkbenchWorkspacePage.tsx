import { useSession } from "../modules/identity/session-context";
import { useWorkbench } from "../modules/matching/hooks/useWorkbench";
import { WorkbenchPage } from "../modules/matching/pages/WorkbenchPage";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { useViewNavigate } from "./useViewNavigate";

export default function WorkbenchWorkspacePage() {
  const navigate = useViewNavigate();
  const state = useWorkbench();
  const { user } = useSession();
  return (
    <AppFrame
      groups={navigation}
      activeId="workbench"
      onNavigate={navigate}
      title="总体工作台"
      description="当前业务端的开票进度、供应商待收金额与待办事项"
    >
      <WorkbenchPage state={state} pages={user?.pages ?? []} />
    </AppFrame>
  );
}
