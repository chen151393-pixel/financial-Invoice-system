import { useState } from "react";
import { Button, Field, FilterBar } from "../../../shared/components/ui";

export interface BoardSearchValues {
  supplierName: string;
  companyName: string;
  declarationNo: string;
  containerNo: string;
}

function sameSearch(left: BoardSearchValues, right: BoardSearchValues) {
  return (
    left.supplierName === right.supplierName &&
    left.companyName === right.companyName &&
    left.declarationNo === right.declarationNo &&
    left.containerNo === right.containerNo
  );
}

export function BoardSearch({
  values,
  busy,
  filtered,
  onSearch,
  onClear,
  onRefresh,
}: {
  values: BoardSearchValues;
  busy: boolean;
  filtered: boolean;
  onSearch: (values: BoardSearchValues) => void;
  onClear: () => void;
  onRefresh: () => void;
}) {
  const [draft, setDraft] = useState(values);
  const [applied, setApplied] = useState(values);
  // 地址恢复或清除条件时同步输入值，保持输入框和按钮挂载，避免查询后丢失键盘焦点。
  if (!sameSearch(applied, values)) {
    setApplied(values);
    setDraft(values);
  }
  const edited = !sameSearch(draft, values);
  return (
    <FilterBar
      embedded
      onSubmit={() => {
        if (!busy) onSearch(draft);
      }}
      pending={edited ? "条件已修改，点击「查询」生效；多个条件同时满足" : undefined}
      actions={
        <>
          <Button variant="primary" type="submit" disabled={busy}>
            {busy ? "查询中…" : "查询"}
          </Button>
          <Button
            disabled={busy || (!filtered && !Object.values(draft).some(Boolean))}
            onClick={() => {
              setDraft({ supplierName: "", companyName: "", declarationNo: "", containerNo: "" });
              onClear();
            }}
          >
            清除
          </Button>
          <Button disabled={busy} onClick={onRefresh}>
            刷新
          </Button>
        </>
      }
    >
      <Field label="供应商" grow>
        <input
          type="search"
          name="supplierName"
          placeholder="输入供应商名称或关键词"
          value={draft.supplierName}
          onChange={(event) => setDraft({ ...draft, supplierName: event.target.value })}
        />
      </Field>
      <Field label="采购抬头">
        <input
          type="search"
          name="companyName"
          placeholder="输入采购公司名称或关键词"
          value={draft.companyName}
          onChange={(event) => setDraft({ ...draft, companyName: event.target.value })}
        />
      </Field>
      <Field label="真实报关单号">
        <input
          type="search"
          name="declarationNo"
          placeholder="输入全部或部分报关单号"
          value={draft.declarationNo}
          onChange={(event) => setDraft({ ...draft, declarationNo: event.target.value })}
        />
      </Field>
      <Field label="货柜号">
        <input
          type="search"
          name="containerNo"
          placeholder="输入全部或部分货柜号"
          value={draft.containerNo}
          onChange={(event) => setDraft({ ...draft, containerNo: event.target.value })}
        />
      </Field>
    </FilterBar>
  );
}
