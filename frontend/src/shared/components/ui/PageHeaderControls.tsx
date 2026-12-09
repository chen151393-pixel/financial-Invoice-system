import { createContext, useContext, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** 公共框架内部提供挂载点，业务页面仍持有查询与禁用状态。 */
export const PageHeaderControlsContext = createContext<HTMLElement | null>(null);

/** 将页面级筛选呈现在页头；独立预览或服务端渲染时保留原位置。 */
export function PageHeaderControls({ children }: { children: ReactNode }) {
  const target = useContext(PageHeaderControlsContext);
  return target ? createPortal(children, target) : children;
}
