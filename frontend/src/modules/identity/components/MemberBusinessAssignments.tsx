import type { BusinessLine, UserBusinessDetail } from "../business-types";

export function MemberBusinessAssignments({
  detail,
  lines: selected,
  disabled,
  onChange,
}: {
  detail: UserBusinessDetail;
  lines: BusinessLine[];
  disabled: boolean;
  onChange: (lines: BusinessLine[]) => void;
}) {
  const lines: { code: BusinessLine; label: string }[] = [
    { code: "trade", label: "外贸" },
    { code: "ecommerce", label: "电商" },
  ];
  return (
    <fieldset disabled={disabled || !detail.allowed} title={!detail.allowed ? detail.reason : undefined}>
      <legend>负责业务</legend>
      <div className="identity-business__choices">
        {lines.map((line) => (
          <label key={line.code}>
            <input
              type="checkbox"
              aria-label={`负责业务 · ${line.label}`}
              checked={selected.includes(line.code)}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? [...selected, line.code]
                    : selected.filter((value) => value !== line.code),
                )
              }
            />
            {line.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
