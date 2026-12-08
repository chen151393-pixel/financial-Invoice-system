import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";
import { useState } from "react";
import { queryOverview } from "../api/overview-api";
import type { OverviewList, OverviewQuery } from "../types/overview";

type State =
  | { kind: "loading" }
  | { kind: "ready"; result: OverviewList }
  | { kind: "error"; message: string };

export function useSettlementOverview(query: OverviewQuery) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [refresh, setRefresh] = useState(0);

  const live = useLiveQuery({
    start: () => setState({ kind: "loading" }),
    queryKey: JSON.stringify([query, refresh]),
    read: (signal) => queryOverview(query, signal),
    receive: (result) => setState({ kind: "ready", result }),
    fail: (reason) =>
      setState({ kind: "error", message: reason instanceof Error ? reason.message : "收汇总览读取失败" }),
  });

  return { state, liveError: live.error, reload: () => setRefresh((value) => value + 1), revision: refresh };
}
