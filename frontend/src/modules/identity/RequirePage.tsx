import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { homePath, type View } from "../../app/paths";
import { useSession } from "./session-context";

/** 只按后端页面列表跳转；详情与列表共用同一权限。 */
export function RequirePage({ view, children }: { view: View; children: ReactNode }) {
  const { user } = useSession();
  const location = useLocation();
  if (!user?.pages?.includes(view)) return <Navigate to={homePath(user?.pages)} replace />;
  if (
    user.activeLine &&
    ["invoice-followup", "invoice-recovery", "supplier-profiles", "writeback", "customs-match"].includes(view)
  ) {
    const params = new URLSearchParams(location.search);
    if (params.get("businessLine") !== user.activeLine) {
      params.set("businessLine", user.activeLine);
      return (
        <Navigate
          replace
          to={{ pathname: location.pathname, search: params.toString(), hash: location.hash }}
          state={location.state}
        />
      );
    }
  }
  return children;
}
