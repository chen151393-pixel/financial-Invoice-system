import { useEffect, useEffectEvent, useState } from "react";
import { queryDeclarationDetails } from "../api";
import type { ComparisonGroup, DeclarationDetails } from "../types";

const VERSION_CHANGED = "报关快照已更新，请刷新列表后查看明细。";

function detailKey(group: DeclarationDetails) {
  return JSON.stringify([
    group.id,
    group.contentSha256,
    group.calculatedAt ?? null,
    group.calculationStatus ?? "ready",
  ]);
}

function isCurrent(group: ComparisonGroup, detail: DeclarationDetails | undefined) {
  return detail && detailKey(group) === detailKey(detail);
}

export function useReviewDetails(groups: ComparisonGroup[]) {
  const [rows, setRows] = useState<Record<string, DeclarationDetails>>({});
  const [failure, setFailure] = useState({ key: "", message: "" });
  const [attempt, setAttempt] = useState(0);
  const requestKey = JSON.stringify([groups.map(detailKey).sort(), attempt]);
  const missingGroups = useEffectEvent(() => groups.filter((group) => !isCurrent(group, rows[group.id])));

  useEffect(() => {
    const missing = missingGroups();
    if (!missing.length) return;

    const controller = new AbortController();
    const signal = controller.signal;
    void queryDeclarationDetails(
      missing.map((group) => group.id),
      signal,
    )
      .then((response) => {
        if (signal.aborted) return;
        const returned = Object.fromEntries(response.map((row) => [row.id, row]));
        setRows((current) => ({ ...current, ...returned }));
        if (missing.some((group) => !isCurrent(group, returned[group.id]))) {
          setFailure({ key: requestKey, message: VERSION_CHANGED });
        }
      })
      .catch((error) => {
        if (!signal.aborted) {
          setFailure({
            key: requestKey,
            message: error instanceof Error ? error.message : "报关明细读取失败",
          });
        }
      });
    return () => controller.abort();
  }, [requestKey]);

  return {
    get(group: ComparisonGroup): ComparisonGroup | undefined {
      const detail = rows[group.id];
      return isCurrent(group, detail)
        ? { ...group, customsLines: detail.customsLines, unlinkedLines: detail.unlinkedLines }
        : undefined;
    },
    error: failure.key === requestKey ? failure.message : "",
    retry: () => setAttempt((value) => value + 1),
  };
}
