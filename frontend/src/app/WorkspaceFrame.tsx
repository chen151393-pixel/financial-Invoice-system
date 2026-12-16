import { useLocation, useNavigate } from "react-router";
import { AppFrame as Frame } from "../shared/components/AppFrame";
import { SessionMenu } from "../modules/identity/SessionMenu";
import { useSession } from "../modules/identity/session-context";
import { Badge, Segmented } from "../shared/components/ui";
import { switchWorkspace } from "../shared/api/workspace";
import { subViewPath, workspaceSwitchPath } from "./paths";
import { prefetchWorkspace } from "./workspace-preload";

/**
 * 在应用装配层注入身份操作，公共框架不依赖业务模块。
 * 菜单按后端页面权限过滤，空分组不展示；接口仍由后端校验。
 * 子页面随所属菜单项的页面权限展示，点击后按 paths.ts 的地址跳转。
 */
export function AppFrame<Id extends string>(props: Parameters<typeof Frame<Id>>[0]) {
  const { user } = useSession();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const groups = props.groups
    .map((group) => ({ ...group, items: group.items.filter((item) => user?.pages?.includes(item.id)) }))
    .filter((group) => group.items.length > 0);
  return (
    <Frame
      {...props}
      groups={groups}
      onPrefetch={(id) => void prefetchWorkspace(id)}
      onNavigateChild={(id) => {
        const path = subViewPath(id);
        if (path) void navigate(path);
      }}
      workspaceControl={
        user?.activeLine &&
        (user.accessLines.length > 1 ? (
          <Segmented
            label="当前业务端"
            value={user.activeLine}
            options={user.accessLines.map((line) => ({
              value: line,
              label: line === "ecommerce" ? "电商端" : "外贸端",
            }))}
            onChange={(line) =>
              switchWorkspace(line, workspaceSwitchPath(props.activeId, pathname, user.pagesByLine[line]))
            }
          />
        ) : (
          <Badge tone="info">{user.activeLine === "trade" ? "外贸端" : "电商端"}</Badge>
        ))
      }
      sessionActions={<SessionMenu />}
    />
  );
}
