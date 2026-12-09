import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import { useSession } from "../modules/identity/session-context";
import { CustomsWorkspaceDemoPage } from "../modules/review/demo/CustomsWorkspaceDemoPage";
import { businessLineOptions } from "../modules/review/demo/customs-demo-data";
import type { BusinessLine } from "../modules/review/demo/customs-demo-types";
import { BusinessSuppliersDemo } from "../modules/task/demo/BusinessSuppliersDemo";
import { BusinessFollowupDemo } from "../modules/task/demo/BusinessFollowupDemo";
import { BusinessRecoveryDemo } from "../modules/task/demo/BusinessRecoveryDemo";
import { BusinessWritebackDemo } from "../modules/writeback/demo/BusinessWritebackDemo";
import { Alert, Badge, Segmented, Tabs } from "../shared/components/ui";
import { AppFrame } from "./WorkspaceFrame";
import { ProcurementDemoState } from "./ProcurementDemoState";
import {
  legacyProcurementDemoPanel,
  procurementDemoPanel,
  procurementDemoPanels,
  procurementDemoPath,
  type ProcurementDemoPanel,
} from "./procurement-demo-navigation";
import { navigation } from "./navigation";
import { paths, type View } from "./paths";
import { useViewNavigate } from "./useViewNavigate";
import "./customs-demo-workspace.css";

export default function CustomsDemoWorkspacePage() {
  const navigateFormal = useViewNavigate();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { user } = useSession();
  const [params] = useSearchParams();
  const businessLine: BusinessLine = params.get("businessLine") === "trade" ? "trade" : "ecommerce";
  const current = procurementDemoPanel(pathname);
  const legacyPanel =
    pathname === paths.customsWorkspaceDemo ? legacyProcurementDemoPanel(params.get("panel")) : undefined;
  const label = businessLine === "ecommerce" ? "电商" : "外贸";
  const groups = navigation.map((group) => ({
    ...group,
    items: group.items.filter(
      (item) => businessLine === "trade" || !["finance", "pl", "match"].includes(item.id),
    ),
  }));
  const tabs = procurementDemoPanels.filter((item) => user?.pages.includes(item.view));
  const go = (panel: ProcurementDemoPanel) => {
    void navigate(procurementDemoPath(panel, businessLine));
  };
  function navigateView(view: View) {
    const target = procurementDemoPanels.find((item) => item.view === view);
    if (target) go(target.key);
    else void navigateFormal(view);
  }

  // 旧 panel 链接保留兼容，重定向后使用各页面自身的权限守卫。
  if (legacyPanel && legacyPanel !== "customs")
    return <Navigate replace to={procurementDemoPath(legacyPanel, businessLine)} />;

  let content;
  switch (current.key) {
    case "followup":
      content = <BusinessFollowupDemo businessLine={businessLine} onConfigure={() => go("suppliers")} />;
      break;
    case "recovery":
      content = <BusinessRecoveryDemo businessLine={businessLine} onFollowup={() => go("followup")} />;
      break;
    case "suppliers":
      content = <BusinessSuppliersDemo businessLine={businessLine} />;
      break;
    case "writeback":
      content = <BusinessWritebackDemo businessLine={businessLine} />;
      break;
    default:
      content = <CustomsWorkspaceDemoPage businessLine={businessLine} />;
  }

  return (
    <AppFrame
      groups={groups}
      activeId={current.view}
      onNavigate={navigateView}
      title="采购工作区 · 外贸 / 电商示例"
      description="报关比对、开票跟进、应收看板、供应商配置与 NS 回写共用业务线切换。"
      breadcrumb={<Link to={paths.reviewCustoms}>返回正式海关比对</Link>}
      meta={[{ label: "数据模式", value: "隔离演示" }]}
    >
      <div className="business-demo">
        <Alert tone="warning" title="页面示例 · 全部为虚构数据">
          左侧采购菜单与下方页签均在示例内切换。不连接业务接口，不保存审核、不上传文件、不发送消息或写入 NS。
        </Alert>
        <div className="business-demo__workspace">
          <div className="business-demo__identity">
            <strong>{label}工作区</strong>
            <Badge tone="neutral" dot={false}>
              {current.label}示例
            </Badge>
          </div>
          <Segmented
            label="切换业务线"
            value={businessLine}
            options={businessLineOptions}
            onChange={(value) => {
              void navigate(procurementDemoPath(current.key, value));
            }}
          />
        </div>
        <Tabs label="示例页面" value={current.key} onChange={go} items={tabs} />
        {current.key === "customs" ? (
          <div key={businessLine}>{content}</div>
        ) : (
          <ProcurementDemoState key={`${current.key}-${businessLine}`} label={current.label}>
            {content}
          </ProcurementDemoState>
        )}
      </div>
    </AppFrame>
  );
}
