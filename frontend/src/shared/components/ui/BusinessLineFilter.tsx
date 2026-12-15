import { workspaceLine } from "../../api/http";
import { Field } from "./FilterBar";

export type BusinessLine = "all" | "trade" | "ecommerce";
export interface BusinessAvailability {
  allowed: boolean;
  reason: string;
}

/** 统一业务归属查询控件；仅提交选项，不推断数据归属或业务可操作性。 */
export function BusinessLineFilter({
  value = "all",
  disabled = false,
  onChange,
}: {
  value?: BusinessLine;
  disabled?: boolean;
  onChange: (value: BusinessLine) => void;
}) {
  if (workspaceLine()) return null;
  return (
    <Field label="业务归属">
      <select
        name="businessLine"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value as BusinessLine)}
      >
        <option value="all">全部</option>
        <option value="trade">外贸</option>
        <option value="ecommerce">电商</option>
      </select>
    </Field>
  );
}
