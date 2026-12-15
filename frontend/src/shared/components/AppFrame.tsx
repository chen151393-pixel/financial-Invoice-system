import { useState, type ReactNode } from "react";
import { Sidebar, type SidebarGroup } from "./Sidebar";
import { PageHeaderControlsContext } from "./ui/PageHeaderControls";
import "./app-frame.css";

/**
 * 页面外壳：白色页头右侧展示只读信息及页面级筛选，
 * 业务按钮一律放在页面内容里，不放在页头。会话操作放在侧栏底部，由应用装配层注入。
 */
export function AppFrame<Id extends string>({
  groups,
  activeId,
  onNavigate,
  onPrefetch,
  activeChildId,
  onNavigateChild,
  title,
  description,
  meta,
  breadcrumb,
  children,
  sessionActions,
  workspaceControl,
}: {
  groups: readonly SidebarGroup<Id>[];
  activeId: Id;
  onNavigate: (id: Id) => void;
  /** 鼠标或键盘导航意图；由应用装配层决定是否预热代码。 */
  onPrefetch?: (id: string) => void;
  /** 侧栏子页面：当前项与点击回调，均由应用装配层提供 */
  activeChildId?: string;
  onNavigateChild?: (id: string) => void;
  title: string;
  description?: ReactNode;
  /** 只读信息，如数据来源；不得放按钮 */
  meta?: readonly { label: string; value: ReactNode }[];
  breadcrumb?: ReactNode;
  children: ReactNode;
  sessionActions?: ReactNode;
  workspaceControl?: ReactNode;
}) {
  const [controlsHost, setControlsHost] = useState<HTMLDivElement | null>(null);
  return (
    <PageHeaderControlsContext.Provider value={controlsHost}>
      <div className="platform-frame app-shell">
        <Sidebar
          groups={groups}
          activeId={activeId}
          onNavigate={onNavigate}
          onPrefetch={onPrefetch}
          activeChildId={activeChildId}
          onNavigateChild={onNavigateChild}
          brand={{ mark: "N", title: "发票对账平台", subtitle: "FINANCE HUB" }}
          footer={sessionActions}
        />
        <main className="platform-frame__main">
          <header className="platform-frame__header">
            <div className="platform-frame__header-inner">
              <div className="platform-frame__heading">
                {breadcrumb && (
                  <nav className="platform-frame__crumb" aria-label="当前位置">
                    {breadcrumb}
                  </nav>
                )}
                <h1>{title}</h1>
                {description && <p>{description}</p>}
              </div>
              <div className="platform-frame__header-side">
                {workspaceControl}
                {meta && meta.length > 0 && (
                  <dl className="platform-frame__meta">
                    {meta.map((item) => (
                      <div key={item.label}>
                        <dt>{item.label}</dt>
                        <dd>{item.value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                <div
                  className="platform-frame__header-controls"
                  role="group"
                  aria-label="页面筛选"
                  ref={setControlsHost}
                />
              </div>
            </div>
          </header>
          <div className="platform-frame__content">{children}</div>
        </main>
      </div>
    </PageHeaderControlsContext.Provider>
  );
}
