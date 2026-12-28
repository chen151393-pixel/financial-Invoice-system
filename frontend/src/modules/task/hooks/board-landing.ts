import type { TaskBoard, TaskBoardQuery } from "../types/board";

/**
 * 查询后当前节点没有任务时改为展示哪个节点；不需要切换时为 null。
 *
 * 先看全部进行中，只有已完成任务时才切到已完成。组数均来自后端，已覆盖当前查询条件。
 */
export function landingNode(
  query: Pick<TaskBoardQuery, "node" | "stage">,
  board: Pick<TaskBoard, "total" | "openTotal" | "nodes">,
): TaskBoardQuery["node"] | null {
  if (board.total > 0) return null;
  const done = board.nodes.some((node) => node.key === "done" && node.count > 0);
  // 带业务状态范围时，不限节点的列表同时包含已完成任务
  if (query.stage) return query.node && (board.openTotal > 0 || done) ? "" : null;
  if (query.node && board.openTotal > 0) return "";
  return query.node !== "done" && done ? "done" : null;
}
