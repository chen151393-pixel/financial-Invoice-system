/** 只读查询调度：页面不可见、离线或正在操作时暂停；一次只允许一个请求。 */
export type LiveEnvironment = {
  available: () => boolean;
  editing: () => boolean;
  subscribe: (wake: () => void) => () => void;
  later: (callback: () => void, delay: number) => ReturnType<typeof setTimeout>;
  cancel: (timer: ReturnType<typeof setTimeout>) => void;
  now: () => number;
};

export function browserLiveEnvironment(): LiveEnvironment {
  return {
    available: () => document.visibilityState !== "hidden" && navigator.onLine !== false,
    editing: () => {
      if (document.querySelector('dialog[open], [aria-modal="true"], [data-live-refresh-lock="true"]'))
        return true;
      const active = document.activeElement;
      if (
        active?.matches(
          'input:not([type="checkbox"]):not([type="radio"]), textarea, select, [contenteditable="true"]',
        )
      )
        return true;
      // 失焦后仍保留审核说明，避免自动更新重建子组件而丢失草稿。
      return Array.from(document.querySelectorAll("textarea")).some(
        (element) => !element.readOnly && !element.disabled && element.value.trim() !== "",
      );
    },
    subscribe(wake) {
      const events = ["visibilitychange", "focusin", "focusout", "input", "change"];
      for (const name of events) document.addEventListener(name, wake);
      for (const name of ["focus", "online", "offline"]) window.addEventListener(name, wake);
      return () => {
        for (const name of events) document.removeEventListener(name, wake);
        for (const name of ["focus", "online", "offline"]) window.removeEventListener(name, wake);
      };
    },
    later: (callback, delay) => setTimeout(callback, delay),
    cancel: (timer) => clearTimeout(timer),
    now: () => Date.now(),
  };
}

export function startLiveQuery<T>({
  read,
  receive,
  fail,
  paused = () => false,
  interval = () => 5000,
  environment = browserLiveEnvironment(),
  onPause = () => {},
}: {
  read: (signal: AbortSignal) => Promise<T>;
  receive: (value: T, background: boolean) => void;
  fail: (error: unknown, background: boolean) => void;
  paused?: () => boolean;
  interval?: () => number;
  environment?: LiveEnvironment;
  onPause?: (paused: boolean) => void;
}) {
  let disposed = false;
  let controller: AbortController | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let deadline: ReturnType<typeof setTimeout> | undefined;
  let loaded = false;
  let waitingToResume = false;
  let failures = 0;
  let denied = false;
  let lastStarted = -Infinity;
  let retryAt = 0;
  const blocked = () => paused() || environment.editing();
  const schedule = (delay: number) => {
    if (timer !== undefined) environment.cancel(timer);
    if (!disposed && !denied) timer = environment.later(() => void run(), delay);
  };
  async function run() {
    timer = undefined;
    if (disposed || denied || controller) return;
    if (!environment.available()) {
      waitingToResume = true;
      return;
    }
    if (loaded && blocked()) {
      waitingToResume = true;
      onPause(true);
      schedule(1000);
      return;
    }
    waitingToResume = false;
    onPause(false);
    const current = new AbortController();
    controller = current;
    lastStarted = environment.now();
    const background = loaded;
    let timedOut = false;
    deadline = environment.later(() => {
      timedOut = true;
      current.abort();
    }, 30000);
    try {
      const value = await read(current.signal);
      if (!disposed && !current.signal.aborted && environment.available() && (!background || !blocked())) {
        failures = 0;
        loaded = true;
        receive(value, background);
      } else if (!disposed && (!environment.available() || (background && blocked()))) {
        waitingToResume = true;
      }
    } catch (error) {
      if (!disposed && (!current.signal.aborted || timedOut)) {
        failures += 1;
        // 身份/权限失效及参数错误交给现有错误流程，不循环重试或重放业务操作。
        const status = error && typeof error === "object" && "status" in error ? error.status : undefined;
        denied =
          typeof status === "number" && status >= 400 && status < 500 && status !== 408 && status !== 429;
        fail(timedOut ? new Error("读取数据超时，请检查网络后重试") : error, background);
      }
    } finally {
      if (deadline !== undefined) environment.cancel(deadline);
      controller = null;
      const delay = Math.min(60000, Math.max(1000, interval()) * 2 ** Math.min(failures, 4));
      retryAt = failures ? environment.now() + delay : 0;
      if (!disposed && !denied && environment.available()) schedule(delay);
    }
  }
  function wake() {
    if (disposed || denied) return;
    if (!environment.available() || (loaded && blocked())) {
      waitingToResume = true;
      onPause(true);
      controller?.abort();
      if (timer !== undefined) environment.cancel(timer);
      timer = undefined;
      // 暂停期间低频检查本地 UI 状态，不发送网络请求。
      if (environment.available()) schedule(1000);
    } else if (waitingToResume && !controller) {
      // 仅从暂停恢复时提前重读；普通聚焦事件沿用已经安排的轮询。
      waitingToResume = false;
      const now = environment.now();
      schedule(Math.max(250, lastStarted + 1000 - now, retryAt - now));
    }
  }
  const unsubscribe = environment.subscribe(wake);
  void run();
  return {
    wake,
    stop() {
      disposed = true;
      controller?.abort();
      if (timer !== undefined) environment.cancel(timer);
      if (deadline !== undefined) environment.cancel(deadline);
      unsubscribe();
    },
  };
}
