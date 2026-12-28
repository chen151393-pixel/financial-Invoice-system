import { useState } from "react";
import {
  Button,
  Field,
  FilterBar,
  SearchInput,
  SearchSelect,
  type SearchSelectOption,
} from "../../../shared/components/ui";
import { useCustomsTitles } from "../useCustomsTitles";
import type { CustomsCounts, CustomsDifferenceKind, CustomsSearch } from "../customs-types";

export const EMPTY_CUSTOMS_SEARCH: CustomsSearch = {
  contractNo: "",
  titleId: "",
  declarationNo: "",
  name: "",
  consignee: "",
  exportFrom: "",
  exportTo: "",
  difference: "",
};

export const DIFFERENCE_LABELS: Record<CustomsDifferenceKind, string> = {
  quantity_mismatch: "数量不一致",
  unit_mismatch: "单位不一致",
  total_mismatch: "总价不一致",
  line_missing: "品名缺行",
};
export const DIFFERENCE_COUNTS: Record<CustomsDifferenceKind, (counts: CustomsCounts) => number> = {
  quantity_mismatch: (c) => c.quantityMismatch,
  unit_mismatch: (c) => c.unitMismatch,
  total_mismatch: (c) => c.totalMismatch,
  line_missing: (c) => c.lineMissing,
};

/**
 * 海关回执查询栏：条件提交给后端筛选，前端不过滤当前页。
 * 差异类型下拉的张数来自后端 counts（随查询条件变化，一张回执可属多类）。
 */
export function CustomsSearchForm({
  busy,
  counts,
  initial,
  onSearch,
}: {
  busy: boolean;
  counts: CustomsCounts | null;
  initial: CustomsSearch;
  onSearch: (criteria: CustomsSearch) => void;
}) {
  const [criteria, setCriteria] = useState(initial);
  const [title, setTitle] = useState<SearchSelectOption | null>(
    initial.titleId ? { value: initial.titleId, label: `账套 ${initial.titleId}` } : null,
  );
  const titles = useCustomsTitles();
  const set = (field: keyof CustomsSearch, value: string) =>
    setCriteria((current) => ({ ...current, [field]: value }));
  return (
    <FilterBar
      embedded
      pending={criteria.titleId !== initial.titleId ? "抬头条件已修改，请点击查询" : undefined}
      onSubmit={() => onSearch(criteria)}
      actions={
        <>
          <Button type="submit" variant="primary" disabled={busy}>
            查询
          </Button>
          <Button
            disabled={busy}
            onClick={() => {
              setCriteria(EMPTY_CUSTOMS_SEARCH);
              setTitle(null);
              onSearch(EMPTY_CUSTOMS_SEARCH);
            }}
          >
            清空
          </Button>
        </>
      }
    >
      <div className="cm-title-filter">
        <SearchSelect
          label="抬头"
          placeholder="全部抬头，可输入名称搜索"
          value={titles.options.find((option) => option.value === title?.value) || title}
          {...titles}
          onChange={(option) => {
            setTitle(option);
            set("titleId", option?.value || "");
          }}
        />
      </div>
      <Field label="出口报关单号" grow>
        <SearchInput
          name="declarationNo"
          value={criteria.declarationNo}
          placeholder="可粘贴多行，逗号或分号分隔"
          onValueChange={(value) => set("declarationNo", value)}
        />
      </Field>
      <Field label="出口合同号" grow>
        <SearchInput
          name="contractNo"
          value={criteria.contractNo}
          placeholder="支持多条合同号，逗号或分号分隔"
          onValueChange={(value) => set("contractNo", value)}
        />
      </Field>
      <Field label="海关商品名称" grow>
        <input
          name="name"
          value={criteria.name}
          maxLength={120}
          placeholder="如 相纸"
          onChange={(event) => set("name", event.target.value)}
        />
      </Field>
      <Field label="境外收货人" grow>
        <input
          name="consignee"
          value={criteria.consignee}
          maxLength={120}
          placeholder="按回执中的名称搜索"
          onChange={(event) => set("consignee", event.target.value)}
        />
      </Field>
      <Field label="出口日期 从">
        <input
          type="date"
          name="exportFrom"
          value={criteria.exportFrom}
          onChange={(event) => set("exportFrom", event.target.value)}
        />
      </Field>
      <Field label="至">
        <input
          type="date"
          name="exportTo"
          aria-label="出口日期 至"
          value={criteria.exportTo}
          onChange={(event) => set("exportTo", event.target.value)}
        />
      </Field>
      <Field label="差异类型">
        <select
          name="difference"
          aria-label="差异类型"
          value={criteria.difference}
          onChange={(event) => set("difference", event.target.value)}
        >
          <option value="">全部类型</option>
          {(Object.keys(DIFFERENCE_LABELS) as CustomsDifferenceKind[]).map((kind) => (
            <option key={kind} value={kind}>
              {counts
                ? `${DIFFERENCE_LABELS[kind]}（${DIFFERENCE_COUNTS[kind](counts)} 张）`
                : DIFFERENCE_LABELS[kind]}
            </option>
          ))}
        </select>
      </Field>
    </FilterBar>
  );
}
