import { StatCard, StatGrid } from "../../../shared/components/ui";
import type { SupplierProfileList, SupplierProfileQuery } from "../types/supplier-group";

const cards = [
  { key: "all", status: "all", label: "全部供应商", glyph: "全", note: "当前业务归属的供应商" },
  { key: "bound", status: "bound", label: "已绑定开票群", glyph: "群", note: "包含已停用的群绑定" },
  { key: "unbound", status: "unbound", label: "未绑定开票群", glyph: "未", note: "仍有采购抬头未绑定群" },
  {
    key: "unassigned",
    status: "unassigned",
    label: "未分配人员",
    glyph: "未",
    note: "无抬头关联或仍缺生效负责人",
  },
  { key: "assigned", status: "assigned", label: "已分配人员", glyph: "人", note: "已维护抬头均有生效负责人" },
  {
    key: "notifyOff",
    status: "notify_off",
    label: "已关闭通知",
    glyph: "关",
    note: "含已关闭通知的采购抬头",
  },
] as const;

export function SupplierProfileStats({
  counts,
  status,
  disabled,
  onSearch,
}: {
  counts: SupplierProfileList["counts"];
  status: SupplierProfileQuery["status"];
  disabled: boolean;
  onSearch: (value: Partial<SupplierProfileQuery>) => void;
}) {
  return (
    <StatGrid label="供应商配置概况" min={175}>
      {cards.map((card) => (
        <StatCard
          key={card.key}
          glyph={card.glyph}
          label={card.label}
          value={`${counts[card.key]} 家`}
          note={card.note}
          selected={
            card.status === "bound"
              ? ["bound", "enabled", "disabled"].includes(status)
              : status === card.status
          }
          disabled={disabled}
          tone={
            (card.status === "unassigned" || card.status === "unbound") && counts[card.key] > 0
              ? "warning"
              : "neutral"
          }
          onSelect={() => onSearch({ status: card.status })}
        />
      ))}
    </StatGrid>
  );
}
