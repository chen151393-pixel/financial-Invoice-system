import { useState, type ReactNode } from "react";
import { Button, Field, FilterBar, SearchInput } from "../../../shared/components/ui";

export interface SearchCriteria {
  supplierName: string;
  declarantName: string;
  documentNo: string;
  purchaseOrderNo?: string;
  containerNo?: string;
  createdFrom: string;
  createdTo: string;
}

const EMPTY: SearchCriteria = {
  supplierName: "",
  declarantName: "",
  documentNo: "",
  createdFrom: "",
  createdTo: "",
};
const COMMON_FIELDS = [
  ["supplierName", "供应商", "输入供应商名称，多条用逗号分隔"],
  ["declarantName", "申报抬头", "输入申报抬头，多条用逗号分隔"],
] as const;
const NS_FIELDS = [
  ...COMMON_FIELDS,
  ["documentNo", "CD 号 / 报关单号", "输入 CD 号或真实报关单号，多条用逗号分隔"],
  ["purchaseOrderNo", "子采购单号", "输入子采购单号，多条用逗号分隔"],
] as const;
const LOGISTICS_FIELDS = [
  ...COMMON_FIELDS,
  ["documentNo", "柜号 / 报关单号", "输入柜号或真实报关单号，多条用逗号分隔"],
  ["containerNo", "货柜号", "输入货柜号，多条用逗号分隔"],
] as const;

export function FinanceSearchForm({
  busy,
  onSearch,
  initial,
  source = "ns",
  children,
}: {
  busy: boolean;
  onSearch: (criteria: SearchCriteria) => void;
  initial?: SearchCriteria;
  source?: "ns" | "logistics";
  children?: ReactNode;
}) {
  const logistics = source === "logistics";
  const empty = logistics ? { ...EMPTY, containerNo: "" } : { ...EMPTY, purchaseOrderNo: "" };
  const [criteria, setCriteria] = useState(initial ?? empty);
  const dateLabel = logistics ? "实际装柜日期" : "报关单创建日期";
  return (
    <FilterBar
      embedded
      onSubmit={() => onSearch(criteria)}
      actions={
        <>
          <Button type="submit" variant="primary" disabled={busy}>
            查询
          </Button>
          <Button
            disabled={busy}
            onClick={() => {
              setCriteria(empty);
              onSearch(empty);
            }}
          >
            清空
          </Button>
        </>
      }
    >
      {(logistics ? LOGISTICS_FIELDS : NS_FIELDS).map(([field, label, placeholder]) => (
        <Field key={field} label={label} grow>
          <SearchInput
            name={field}
            value={criteria[field] ?? ""}
            placeholder={placeholder}
            onValueChange={(value) => setCriteria((current) => ({ ...current, [field]: value }))}
          />
        </Field>
      ))}
      <Field label={`${dateLabel} 从`}>
        <input
          type="date"
          name="createdFrom"
          value={criteria.createdFrom}
          onChange={(event) => setCriteria((current) => ({ ...current, createdFrom: event.target.value }))}
        />
      </Field>
      <Field label="至">
        <input
          type="date"
          name="createdTo"
          aria-label={`${dateLabel} 至`}
          value={criteria.createdTo}
          onChange={(event) => setCriteria((current) => ({ ...current, createdTo: event.target.value }))}
        />
      </Field>
      {children}
    </FilterBar>
  );
}
