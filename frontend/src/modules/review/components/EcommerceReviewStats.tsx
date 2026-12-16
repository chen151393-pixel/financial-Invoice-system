import { StatCard, StatGrid } from "../../../shared/components/ui";
import { ecommerceReviewLabels } from "../ecommerce-review-filters";
import type { EcommerceReviewResult, EcommerceReviewStatus } from "../ecommerce-review-api";

const cards = [
  ["waiting_review", "审", "warning", "待海关、待财务或财务依据待复核"],
  ["anomaly", "异", "warning", "比对差异、来源问题或任务待恢复"],
  ["unit_mismatch", "单", "warning", "物流申报单位与海关成交单位不一致"],
  ["auto", "自", "primary", "符合海关自动审核条件"],
  ["customs_approved", "关", "success", "当前海关审核有效，海关通过后生成子采购"],
  ["approved_this_month", "月", "info", "按北京时间统计本月有效财务审核"],
] as const;

export function EcommerceReviewStats({
  counts,
  selected,
  busy,
  onSelect,
}: {
  counts: EcommerceReviewResult["counts"];
  selected: EcommerceReviewStatus;
  busy: boolean;
  onSelect: (status: EcommerceReviewStatus) => void;
}) {
  return (
    <StatGrid label="电商核对概况">
      {cards.map(([status, glyph, tone, note]) => (
        <StatCard
          key={status}
          glyph={glyph}
          tone={tone === "warning" && counts[status] === 0 ? "neutral" : tone}
          label={ecommerceReviewLabels[status]}
          value={counts[status] === undefined ? "—" : `${counts[status]} 张`}
          note={note}
          selected={selected === status}
          disabled={busy || counts[status] === undefined}
          onSelect={() => onSelect(status)}
        />
      ))}
    </StatGrid>
  );
}
