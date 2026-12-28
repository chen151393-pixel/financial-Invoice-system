import { Button } from "../../../shared/components/ui";
import type { RecoveryBoard, RecoveryQuery } from "../types/recovery";

/**
 * 清单为空时，当前条件在别处的任务数；没有填写条件或别处也没有时为 null。
 * 没有条件的空清单属正常，不提示去别处找。
 */
export function tasksElsewhere(board: RecoveryBoard, query: RecoveryQuery) {
  if (!(query.memberId || query.companyId || query.supplierName || query.orderNo)) return null;
  const here = board.cards.due.tasks;
  const everywhere = board.matchedTasks ?? 0;
  const months = board.month !== "all" && everywhere > here ? everywhere : 0;
  return here || months ? { here, months } : null;
}

/** 当前条件在别处有任务时的入口。看板按月看金额，不自动换月份，由用户点击切换。 */
export function RecoveryElsewhere({
  board,
  found,
  query,
  busy,
  onSearch,
}: {
  board: RecoveryBoard;
  found: { here: number; months: number };
  query: RecoveryQuery;
  busy: boolean;
  onSearch: (query: RecoveryQuery) => void;
}) {
  return (
    <div className="rv-elsewhere">
      {found.here > 0 && (
        <Button disabled={busy} onClick={() => onSearch({ ...query, view: "due", page: 1 })}>
          查看{board.month === "all" ? "全部月份" : board.monthLabel}应收回（{found.here} 个）
        </Button>
      )}
      {found.months > 0 && (
        <Button disabled={busy} onClick={() => onSearch({ ...query, month: "all", view: "due", page: 1 })}>
          查看全部月份（{found.months} 个）
        </Button>
      )}
    </div>
  );
}
