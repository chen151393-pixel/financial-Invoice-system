import { CurrencyEvidenceForm } from "./CurrencyEvidenceForm";
import { useState } from "react";
import { Button, ErrorState, Skeleton } from "../../../shared/components/ui";
import type { ReviewLinks } from "../approval-progress";
import { useDialog } from "../hooks/useDialog";
import { useReviewDetails } from "../hooks/useReviewDetails";
import type { ComparisonGroup, CurrencyEvidence } from "../types";
import { ApprovalProgressDetail } from "./ApprovalProgressCells";

export function ReviewDialog({
  group: summary,
  needsDetails = false,
  busy,
  error,
  onClose,
  onApprove,
  links,
}: {
  group: ComparisonGroup;
  needsDetails?: boolean;
  busy: boolean;
  error: string;
  onClose: () => void;
  onApprove: (note: string, evidence: CurrencyEvidence[]) => void;
  links?: ReviewLinks;
}) {
  const ref = useDialog();
  const [note, setNote] = useState("");
  const [evidence, setEvidence] = useState<CurrencyEvidence[]>([]);
  const details = useReviewDetails(needsDetails ? [summary] : []);
  const detail = needsDetails ? details.get(summary) : summary;
  const group = detail ?? summary;
  const approved = group.review.status === "approved";
  const reviewLines = [
    ...group.customsLines.flatMap((row) =>
      row.purchaseLines.map((line) => ({
        line,
        label: `报关第 ${row.lineNo} 行`,
        key: `${row.id}:${line.id}`,
      })),
    ),
    ...group.unlinkedLines.map((line) => ({ line, label: "关联子采购明细", key: `order:${line.id}` })),
  ];
  return (
    <dialog
      ref={ref}
      className="fr-dialog fr-dialog--group"
      aria-labelledby="finance-review-title"
      onCancel={(event) => {
        if (busy) event.preventDefault();
        else onClose();
      }}
    >
      <header>
        <div>
          <h2 id="finance-review-title">{approved ? "报关单审核记录" : "审核整张报关单"}</h2>
          <p>
            {group.recordNumber} · {group.pl}
          </p>
        </div>
        <button className="fr-close" disabled={busy} onClick={onClose} aria-label="关闭审核窗口">
          ×
        </button>
      </header>
      <div className="fr-dialog__body">
        <p className="fr-dialog__hint">
          {approved
            ? "该报关单审核结果已保存。"
            : "请核对本张报关单及关联子采购明细。财务通过后会冻结开票数量、单位和含税金额。两项审核均通过后，系统处理开票任务。"}
        </p>
        {approved && group.approvalProgress && (
          <>
            <p className="fr-dialog__hint" role="status">
              开票进度：{group.approvalProgress.label}
              {group.approvalProgress.reason && `。${group.approvalProgress.reason}`}
            </p>
            <ApprovalProgressDetail
              progress={group.approvalProgress}
              links={links}
              page="finance"
              declarationNo={group.declaration}
            />
          </>
        )}
        <div className="fr-scope-heading">
          <strong>本次审核范围</strong>
          <span>
            {group.customsCount} 条报关行 · {group.purchaseCount} 条采购明细
          </span>
        </div>
        {!detail &&
          (details.error ? (
            <ErrorState
              title="审核明细暂时无法加载"
              message={details.error}
              action={<Button onClick={details.retry}>重试</Button>}
            />
          ) : (
            <Skeleton label="正在读取本次审核的明细" />
          ))}
        <ul className="fr-scope-lines">
          {reviewLines.map(({ line, label, key }) => (
            <li key={key}>
              <div className="fr-scope-line__heading">
                <strong>{line.name}</strong>
                <small>{label}</small>
              </div>
              <p>
                {line.child} · {line.supplier}
              </p>
              <div className="fr-scope-line__values">
                <span>
                  {line.scope === "order" ? "子单数量" : "本次数量"}
                  <b>
                    {line.quantity} {line.unit}
                  </b>
                </span>
                <span>
                  {line.scope === "order" ? "订单金额" : "本次采购金额"} · {line.currency || "未提供币种"}
                  <b>{line.amount || "未提供"}</b>
                </span>
              </div>
            </li>
          ))}
        </ul>
        {reviewLines.some(({ line }) => line.scope === "order") && (
          <p className="fr-dialog__hint">
            开票口径为子采购的采购数量、单位和含税金额；金额缺失的行审核后只能人工按差异结束。
          </p>
        )}
        {group.currencyEvidenceSummary?.map((evidence) => (
          <p key={evidence} className="fr-status-note">
            已核实结算币种 · {evidence}
          </p>
        ))}
        {!approved && (
          <CurrencyEvidenceForm
            checks={group.currencyChecks ?? []}
            value={evidence}
            onChange={setEvidence}
            busy={busy}
          />
        )}
        {approved ? (
          <dl className="fr-record">
            <div>
              <dt>审核人</dt>
              <dd>{group.review.reviewedByName || group.review.reviewedBy || "未记录"}</dd>
            </div>
            <div>
              <dt>审核时间</dt>
              <dd>{group.review.reviewedAt}</dd>
            </div>
            <div>
              <dt>审核备注</dt>
              <dd>{group.review.note || "无备注"}</dd>
            </div>
          </dl>
        ) : (
          <label className="fr-note-label" htmlFor="finance-note">
            审核备注 <span>选填</span>
            <textarea
              id="finance-note"
              disabled={busy}
              rows={3}
              maxLength={300}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
        )}
        {group.review.reason && <p className="fr-error">{group.review.reason}</p>}
        {error && (
          <p className="fr-error" role="alert">
            {error}
          </p>
        )}
        {busy && <p role="status">正在保存审核结果，请稍候…</p>}
      </div>
      <footer>
        {approved && (
          <Button disabled title="供应商通知接口预留，尚未接入">
            通知供应商（预留）
          </Button>
        )}
        <Button disabled={busy} onClick={onClose}>
          {approved ? "关闭" : "取消"}
        </Button>
        {!approved && (
          <Button
            variant="primary"
            disabled={busy || !detail || !group.review.allowed}
            onClick={() => onApprove(note, evidence)}
          >
            {busy ? "保存中…" : "整单审核通过"}
          </Button>
        )}
      </footer>
    </dialog>
  );
}
