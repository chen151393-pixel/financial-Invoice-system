import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { useState } from "react";
import { querySettlementProgress } from "../api/progress-api";
import type { SettlementProgress } from "../types/progress";
type State = { kind: "ready"; result: SettlementProgress } | { kind: "error"; message: string };
export function useSettlementProgress(consignee: string, currency: string, revision: string) {
  const key = JSON.stringify([consignee, currency, revision]);
  const [snapshot, setSnapshot] = useState<{ key: string; state: State }>();
  const live = useLiveQuery({
    queryKey: key,
    read: (signal) => querySettlementProgress({ consignee, currency }, signal),
    receive: (result) => setSnapshot({ key, state: { kind: "ready", result } }),
    fail: (error) =>
      setSnapshot({
        key,
        state: { kind: "error", message: error instanceof Error ? error.message : "结汇进度读取失败" },
      }),
  });
  return snapshot?.key === key ? { ...snapshot.state, liveError: live.error } : { kind: "loading" as const };
}
