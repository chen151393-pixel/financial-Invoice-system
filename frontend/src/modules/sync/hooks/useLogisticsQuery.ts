import { useState } from "react";
import { useLiveQuery } from "../../../shared/hooks/useLiveQuery";

/** 沿用共享可见页轮询，只刷新读接口；查询变化后不展示上一个范围。 */
export function useLogisticsQuery<T>(key: string, read: (signal: AbortSignal) => Promise<T>, paused = false) {
  const [loaded, setLoaded] = useState<{ key: string; value: T } | null>(null);
  const [failure, setFailure] = useState<{ key: string; message: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const live = useLiveQuery({
    queryKey: `${key}:${attempt}`,
    read,
    paused,
    receive(value) {
      setLoaded({ key, value });
      setFailure(null);
    },
    fail(error) {
      setFailure({ key, message: error instanceof Error ? error.message : "读取失败" });
    },
  });
  return {
    data: loaded?.key === key ? loaded.value : null,
    error: failure?.key === key ? failure.message : live.error,
    refresh: () => setAttempt((value) => value + 1),
  };
}
