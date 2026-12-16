import { useEffect, useState } from "react";
import { Button } from "../../../shared/components/ui";
import { logisticsJobDetail, type LogisticsJob } from "../api/logistics-api";

function IssueDetails({ requestId }: { requestId: string }) {
  const [load, setLoad] = useState<{ job: LogisticsJob } | { error: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void logisticsJobDetail(requestId, controller.signal).then(
      (job) => {
        if (!controller.signal.aborted) setLoad({ job });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) {
          setLoad({ error: error instanceof Error ? error.message : "开票资料问题读取失败" });
        }
      },
    );
    return () => controller.abort();
  }, [requestId, attempt]);

  if (!load) return <small role="status">正在读取问题明细…</small>;
  if ("error" in load) {
    return (
      <>
        <small role="alert">{load.error}</small>
        <Button
          size="sm"
          onClick={() => {
            setLoad(null);
            setAttempt((value) => value + 1);
          }}
        >
          重试
        </Button>
      </>
    );
  }
  const result = load.job.result;
  if (!result?.invoicingIssues?.length) return <small>该次作业暂无可查看的问题明细。</small>;

  return (
    <>
      <ul>
        {result.invoicingIssues.map((issue, index) => (
          <li key={`${issue.containerNo}:${issue.declarationNo}:${index}`}>
            <strong>
              货柜号 {issue.containerNo} · {issue.declarationNo}
            </strong>
            <span>
              {issue.customsTitle} · 第 {issue.pageNo} 页
            </span>
            {issue.rows?.length ? (
              <ul>
                {issue.rows.map((row) => (
                  <li className="sync-logistics__issue-row" key={row.rowNumber}>
                    <strong>
                      第 {row.rowNumber} 行 · {row.productName?.trim() || "品名未记录"}
                    </strong>
                    {row.sequence && <span>报关项号 {row.sequence}</span>}
                    {row.reasons.map((reason, reasonIndex) => (
                      <span key={`${reason}:${reasonIndex}`}>{reason}</span>
                    ))}
                  </li>
                ))}
              </ul>
            ) : (
              <span>未能定位问题行。</span>
            )}
            {!!issue.unlocatedFields && <span>{issue.unlocatedFields} 个字段问题无法定位到具体行。</span>}
            {issue.omittedFields > 0 && <span>另有 {issue.omittedFields} 个字段问题未在此展开。</span>}
          </li>
        ))}
      </ul>
      {!!result.omittedDeclarations && <p>另有 {result.omittedDeclarations} 份资料未在此展开。</p>}
    </>
  );
}

export function LogisticsInvoicingIssues({ requestId, count }: { requestId: string; count: number }) {
  const [requested, setRequested] = useState(false);
  return (
    <details
      className="sync-logistics__issues"
      onToggle={(event) => {
        if (event.currentTarget.open) setRequested(true);
      }}
    >
      <summary>查看 {count} 份开票资料问题</summary>
      {requested && <IssueDetails requestId={requestId} />}
    </details>
  );
}
