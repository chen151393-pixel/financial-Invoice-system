import type { SelectHTMLAttributes } from "react";

/** 表格内的原生单选框：列头提供可见标签，aria-label 补充当前行对象。复用 Field 控件样式。 */
export function TableSelect({
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { "aria-label": string }) {
  return <select {...props} className={["ui-table-select", className].filter(Boolean).join(" ")} />;
}
