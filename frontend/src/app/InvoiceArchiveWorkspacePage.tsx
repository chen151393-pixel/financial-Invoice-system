import { Link } from "react-router";
import { InvoiceArchivePage } from "../modules/matching/pages/InvoiceArchivePage";
import { AppFrame } from "./WorkspaceFrame";
import { navigation } from "./navigation";
import { paths } from "./paths";
import { useViewNavigate } from "./useViewNavigate";

export default function InvoiceArchiveWorkspacePage() {
  const navigateView = useViewNavigate();
  return (
    <AppFrame
      groups={navigation}
      activeId="match"
      onNavigate={navigateView}
      title="发票自动归档"
      description="比对通过后自动下载柠檬云发票并存入共享盘，这里列出两个业务端尚未完成的发票"
      breadcrumb={<Link to={paths.matching}>比对审核队列</Link>}
    >
      <InvoiceArchivePage />
    </AppFrame>
  );
}
