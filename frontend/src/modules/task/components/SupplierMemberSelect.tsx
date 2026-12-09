import { useState, type RefObject } from "react";
import { SearchSelect, type SearchSelectOption } from "../../../shared/components/ui";
import { useSupplierMembers } from "../hooks/useSupplierMembers";

export function SupplierMemberSelect({
  value,
  valueName,
  label = "采购负责人",
  disabled,
  onChange,
  table = false,
  form,
  controlRef,
  businessLine = "trade",
}: {
  value: string;
  valueName?: string;
  label?: string;
  disabled: boolean;
  onChange: (value: string) => void;
  table?: boolean;
  form?: string;
  controlRef?: RefObject<HTMLInputElement | null>;
  businessLine?: "trade" | "ecommerce";
}) {
  const members = useSupplierMembers(!disabled, businessLine);
  const [chosen, setChosen] = useState<SearchSelectOption | null>(null);
  const selected = !value
    ? null
    : chosen?.value === value
      ? chosen
      : { value, label: valueName || "原负责人（请重新选择）" };
  return (
    <SearchSelect
      label={label}
      value={selected}
      options={members.options}
      disabled={disabled}
      loading={members.loading}
      error={members.error}
      onSearch={members.onSearch}
      onRetry={members.onRetry}
      placeholder={`输入${businessLine === "ecommerce" ? "电商" : "外贸"}采购负责人姓名`}
      labelHidden={table}
      overlay={table}
      form={form}
      controlRef={controlRef}
      onChange={(option) => {
        setChosen(option);
        onChange(option?.value || "");
      }}
    />
  );
}
