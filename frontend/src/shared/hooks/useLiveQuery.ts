import { useEffect, useEffectEvent, useRef, useState } from "react";
import { startLiveQuery } from "./live-query";

/** 回调只允许读取；写操作继续由业务显式提交，永不自动重放。 */
export function useLiveQuery<T>({
  queryKey,
  read,
  receive,
  fail,
  start,
  paused = false,
  interval = 5000,
}: {
  queryKey: string;
  read: (signal: AbortSignal) => Promise<T>;
  receive: (data: T, background: boolean) => void;
  fail: (error: unknown) => void;
  start?: () => void;
  paused?: boolean;
  interval?: number;
}) {
  const [failure, setFailure] = useState({ key: "", error: "" });
  const [pauseState, setPauseState] = useState({ key: "", paused: false });
  const control = useRef<ReturnType<typeof startLiveQuery> | null>(null);
  const readLatest = useEffectEvent(read);
  const receiveLatest = useEffectEvent(receive);
  const failLatest = useEffectEvent(fail);
  const startLatest = useEffectEvent(() => start?.());
  const pausedLatest = useEffectEvent(() => paused);
  const intervalLatest = useEffectEvent(() => interval);
  useEffect(() => {
    let fingerprint = "";
    startLatest();
    const current = startLiveQuery({
      read: (signal) => readLatest(signal),
      paused: () => pausedLatest(),
      interval: () => intervalLatest(),
      onPause(value) {
        setPauseState((previous) =>
          previous.key === queryKey && previous.paused === value
            ? previous
            : { key: queryKey, paused: value },
        );
      },
      receive(value, background) {
        setFailure((previous) =>
          previous.key === queryKey && !previous.error ? previous : { key: queryKey, error: "" },
        );
        const next = JSON.stringify(value);
        if (!background || next !== fingerprint) receiveLatest(value, background);
        fingerprint = next;
      },
      fail(reason, background) {
        const message = reason instanceof Error ? reason.message : "数据读取失败，请稍后重试";
        if (background) setFailure({ key: queryKey, error: `自动刷新失败，当前保留上次数据：${message}` });
        else failLatest(reason);
      },
    });
    control.current = current;
    return () => {
      current.stop();
      control.current = null;
    };
  }, [queryKey]);
  useEffect(() => {
    control.current?.wake();
  }, [paused]);
  return {
    error: failure.key === queryKey ? failure.error : "",
    paused: pauseState.key === queryKey && pauseState.paused,
  };
}
