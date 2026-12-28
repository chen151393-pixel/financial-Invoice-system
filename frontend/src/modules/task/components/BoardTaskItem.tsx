import { Link, useSearchParams } from "react-router";
import { supplierTaskPath, taskPath } from "../../../app/paths";
import { Alert, Badge, DataTable, Progress, Stepper } from "../../../shared/components/ui";
import { money } from "../../../shared/format/money";
import type { BoardItem, BoardMember } from "../types/board";
import { NODE_GLYPHS, NODE_TONES } from "./BoardNodeCards";

/** 当前节点标签；有待补资料时在旁边列出名称，不只靠颜色提示。 */
function NodeStatus({ item }: { item: BoardMember }) {
  return (
    <>
      <Badge tone={NODE_TONES[item.currentNode]}>{item.currentLabel}</Badge>
      {!!item.pendingMaterials?.length && (
        <span className="tb-item__pending">尚缺：{item.pendingMaterials.join("、")}</span>
      )}
    </>
  );
}

type Selection = { checked: boolean; disabled: boolean; onToggle: () => void };

/**
 * 开票跟进的任务卡片：摘要与流程常驻，阻塞原因始终可见。
 * 卡片不放节点操作按钮，「跟进详情」直接进入任务当前节点处理。
 * 进入批量模式后，后端允许登记“线下已通知”的任务在节点图标左侧显示勾选框。
 */
export function BoardTaskItem({
  item,
  selection,
  memberSelection,
}: {
  item: BoardItem;
  selection?: Selection;
  memberSelection?: (id: string) => Selection;
}) {
  const [boardParams] = useSearchParams();
  const { task } = item;
  const members = item.grouped ? [] : (item.members ?? []);
  const multiple = members.length > 0;
  const ecommerce = task.businessLine === "ecommerce";
  const title = item.grouped
    ? task.supplier
    : ecommerce
      ? `${task.containerNo || "柜号待补充"}_${task.company}`
      : `${task.recordNumber || "CD 号缺失"} · ${task.declarationNumber || "真实报关单号待补充"}`;
  const name = ecommerce
    ? `${task.supplier} ${task.containerNo || ""}`.trim()
    : `${task.supplier} ${task.recordNumber}`;
  function detailLocation(id: string, grouped: boolean, completed: boolean) {
    const params = new URLSearchParams(boardParams);
    if (grouped && completed) params.set("completed", "1");
    return { pathname: grouped ? supplierTaskPath(id) : taskPath(id), search: params.toString() };
  }
  const detailPath = detailLocation(task.id, Boolean(item.grouped || ecommerce), task.status === "completed");
  return (
    <article className="tb-item" aria-labelledby={`tb-item-${task.id}`}>
      <header className="tb-item__head">
        <div className={`tb-item__leading${selection ? " tb-item__leading--selecting" : ""}`}>
          {selection && item.notifyRecord.allowed && (
            <input
              type="checkbox"
              className="tb-item__check"
              checked={selection.checked}
              disabled={selection.disabled}
              aria-label={`选择 ${name}，用于批量登记已通知`}
              onChange={selection.onToggle}
            />
          )}
          <span className="tb-item__glyph" data-tone={NODE_TONES[item.currentNode]} aria-hidden="true">
            {NODE_GLYPHS[item.currentNode]}
          </span>
        </div>
        <div className="tb-item__summary">
          <div className="tb-item__title">
            <h3 id={`tb-item-${task.id}`}>{multiple ? title : <Link to={detailPath}>{title}</Link>}</h3>
            <NodeStatus item={item} />
          </div>
          <p className="tb-item__meta">
            <span>
              {multiple && !item.grouped
                ? `${item.supplierCount} 家供应商 · ${ecommerce ? `${task.orderNumbers.length} 份合同` : `${members.length} 个任务`}`
                : item.grouped && ecommerce
                  ? [`${task.orderNumbers.length} 份合同`, task.containerNo].filter(Boolean).join(" · ")
                  : item.grouped
                    ? task.recordNumber || "CD 号缺失"
                    : task.supplier}
            </span>
            {(!ecommerce || item.grouped) && <span>{task.company}</span>}
            {ecommerce && task.purchaseOwner != null && (
              <span>采购负责人：{task.purchaseOwner || "待分配"}</span>
            )}
          </p>
        </div>
        <div className="tb-item__money">
          <span>
            待收 <strong>{task.outstandingAmount ? money(task.outstandingAmount) : "金额待确认"}</strong>{" "}
            {task.currency || "币种待确认"}
          </span>
          {task.receiptPercent && task.receiptBarPercent ? (
            <Progress
              width={task.receiptBarPercent}
              text={`已收 ${task.receiptPercent}%`}
              label="收票金额进度"
              tone={item.currentNode === "done" ? "success" : "info"}
            />
          ) : (
            <span>收票进度待确认</span>
          )}
        </div>
        <div className="tb-item__aside">
          <span className="tb-item__waiting">{task.waitingLabel || "等待情况待获取"}</span>
          {!multiple && (
            <div className="tb-item__actions">
              <Link
                className="ui-button ui-button--secondary ui-button--sm"
                to={detailPath}
                aria-label={`${name} 跟进详情`}
              >
                跟进详情
              </Link>
            </div>
          )}
        </div>
      </header>

      {item.blockedReason && (
        <Alert tone="danger" title="暂不能推进">
          {item.blockedReason}
        </Alert>
      )}

      <div className="tb-item__flow">
        <Stepper label={`${title} 任务节点`} steps={item.steps} compact />
      </div>
      {multiple && (
        <DataTable
          label={`${title} 供应商跟进明细`}
          rows={members}
          rowKey={({ task }) => task.id}
          density="compact"
          minWidth={720}
          columns={[
            {
              key: "supplier",
              header: "供应商",
              render: (member) => {
                const choice = member.notifyRecord.allowed && memberSelection?.(member.task.id);
                return (
                  <span className="tb-item__supplier">
                    {choice && (
                      <input
                        className="tb-item__check"
                        type="checkbox"
                        checked={choice.checked}
                        disabled={choice.disabled}
                        onChange={choice.onToggle}
                        aria-label={`选择 ${member.task.supplier} ${ecommerce ? title : member.task.orderNumbers.join("、")}，用于批量登记已通知`}
                      />
                    )}
                    {member.task.supplier}
                  </span>
                );
              },
            },
            {
              key: "orders",
              header: ecommerce ? "合同份数" : "子采购单号",
              render: ({ task }) =>
                ecommerce ? `${task.orderNumbers.length} 份` : task.orderNumbers.join("、") || "—",
            },
            {
              key: "status",
              header: "当前节点",
              render: (member) => (
                <span className="tb-item__status">
                  <NodeStatus item={member} />
                </span>
              ),
            },
            {
              key: "amount",
              header: `待收金额（${task.currency}）`,
              align: "right",
              render: ({ task }) => money(task.outstandingAmount),
            },
            {
              key: "detail",
              header: "操作",
              align: "right",
              width: "100px",
              render: ({ task }) => (
                <Link
                  to={detailLocation(task.id, ecommerce, task.status === "completed")}
                  aria-label={`${task.supplier} ${ecommerce ? title : task.orderNumbers.join("、")} 跟进详情`}
                >
                  跟进详情
                </Link>
              ),
            },
          ]}
        />
      )}
    </article>
  );
}
