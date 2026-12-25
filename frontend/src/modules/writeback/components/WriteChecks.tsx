import { Badge, Card, CardContent, CardHeader, Icon } from "../../../shared/components/ui";
import type { WriteCheckResult } from "../types";

/** 写入前核对结论，由后端给出；写入时后端与 NS 仍会各自重新校验。 */
export function WriteChecks({ checks }: { checks: WriteCheckResult | null }) {
  if (!checks) return null;
  return (
    <Card>
      <CardHeader
        title="写入前核对"
        actions={<Badge tone={checks.passed ? "success" : "warning"}>{checks.summary}</Badge>}
      />
      <CardContent>
        <ul className="wb-checks">
          {checks.items.map((item) => (
            <li key={item.key} data-passed={item.passed}>
              <Icon name={item.passed ? "check" : "alert"} label={item.passed ? "通过" : "须核对"} />
              <span>
                {item.label}
                {!item.passed && <span className="wb-secondary">{item.reason}</span>}
              </span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
