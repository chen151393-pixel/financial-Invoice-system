import type { TaskCompletion } from "../types/task";

/** 完结资料的齐缺清单；missing 影响自动完结，reminders 只提醒补传，均由后端判定。 */
export function CompletionMissing({
  completion,
  ready,
}: {
  completion: TaskCompletion | null;
  ready: string;
}) {
  if (!completion) return <p className="it-help">资料情况待获取</p>;
  const lacking = [...completion.missing, ...(completion.reminders ?? [])];
  return (
    <>
      {!completion.missing.length && <p className="itd-ready">✓ {ready}</p>}
      {lacking.length > 0 && (
        <ul className="itd-missing">
          {lacking.map((name) => (
            <li key={name}>
              <span aria-hidden="true">!</span>
              尚缺：{name}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
