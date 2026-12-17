import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server, matching, task, board, workbench, review, invoices, sync, WorkspaceLoading, SessionContext;
let warmup, liveQuery;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  matching = await server.ssrLoadModule("/src/modules/matching/api/index.ts");
  workbench = await server.ssrLoadModule("/src/modules/matching/api/workbench-api.ts");
  task = await server.ssrLoadModule("/src/modules/task/api/task.ts");
  board = await server.ssrLoadModule("/src/modules/task/api/board.ts");
  review = await server.ssrLoadModule("/src/modules/review/api.ts");
  invoices = await server.ssrLoadModule("/src/modules/invoice/api/invoice.ts");
  sync = await server.ssrLoadModule("/src/modules/sync/api.ts");
  ({ WorkspaceLoading } = await server.ssrLoadModule("/src/app/WorkspaceLoading.tsx"));
  ({ SessionContext } = await server.ssrLoadModule("/src/modules/identity/session-context.ts"));
  warmup = await server.ssrLoadModule("/src/app/workspace-preload.ts");
  liveQuery = await server.ssrLoadModule("/src/shared/hooks/live-query.ts");
});
after(async () => {
  await server?.close();
});

test("导航读取直接发业务请求并传递取消信号，401 不重复检查会话或重放", async (t) => {
  const requests = [];
  let status = 200;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, options });
    return Response.json(status === 200 ? {} : { error: "请先登录" }, { status });
  });
  const controller = new AbortController();
  for (const read of [
    () => matching.getMatchingQueue({}, controller.signal),
    () => matching.getInvoiceMatching("1", controller.signal),
    () => matching.queryInvoiceMatchList({}, controller.signal),
    () => matching.getInvoiceTotals({}, controller.signal),
    () => workbench.queryWorkbench({}, controller.signal),
    () => task.getTask("1", controller.signal),
    () => task.getSupplierTask("1", false, controller.signal),
    () => board.queryTaskBoard({}, controller.signal),
    () => review.queryDeclarations({}, controller.signal),
    () => invoices.getInvoiceStats(new URLSearchParams(), controller.signal),
    () => invoices.getImportConfiguration(controller.signal),
    () => sync.getSources(controller.signal),
  ]) {
    requests.length = 0;
    await read();
    assert.equal(requests.length, 1);
    assert.notEqual(requests[0].url, "/api/session");
    assert.equal(requests[0].options.signal, controller.signal);
  }
  status = 401;
  requests.length = 0;
  await assert.rejects(matching.getInvoiceMatching("1"), { message: "请先登录", status: 401 });
  assert.equal(requests.length, 1);
});

test("页面代码加载时保留授权菜单、当前页面和读屏提示", () => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(
        SessionContext,
        {
          value: {
            phase: "ready",
            user: { name: "测试财务", roles: [], pages: ["invoice-followup", "finance"] },
            signOut: async () => {},
          },
        },
        createElement(WorkspaceLoading, { view: "invoice-followup", label: "开票跟进" }),
      ),
    ),
  );
  assert.match(html, /<main/);
  assert.match(html, /<h1>开票跟进<\/h1>/);
  assert.match(html, /aria-label="正在加载开票跟进…"/);
  assert.match(html, /财务核对/);
  assert.doesNotMatch(html, /供应商档案|数据同步/);
  assert.match(html, /aria-current="page"/);
});

test("菜单意图只预热目标代码，并发意图复用一次加载", async (t) => {
  let finish;
  const calls = [];
  t.mock.method(warmup.workspaceLoaders, "workbench", () => {
    calls.push("workbench");
    return new Promise((resolve) => (finish = resolve));
  });
  t.mock.method(globalThis, "fetch", () => {
    throw new Error("代码预热不得读取业务接口");
  });
  assert.equal(calls.length, 0);
  const first = warmup.prefetchWorkspace("workbench");
  const second = warmup.prefetchWorkspace("workbench");
  assert.equal(first, second);
  await Promise.resolve();
  assert.deepEqual(calls, ["workbench"]);
  finish();
  assert.equal(await first, true);
  assert.equal(await warmup.prefetchWorkspace("workbench"), true);
  assert.deepEqual(calls, ["workbench"]);
  assert.equal(await warmup.prefetchWorkspace("unknown"), false);
});

test("预热失败不刷新当前页面，下次意图可重新加载", async (t) => {
  let attempts = 0;
  t.mock.method(warmup.workspaceLoaders, "finance", () => {
    if (++attempts === 1) return Promise.reject(new Error("network unavailable"));
    return Promise.resolve({});
  });
  assert.equal(await warmup.prefetchWorkspace("finance"), false);
  assert.equal(await warmup.prefetchWorkspace("finance"), true);
  assert.equal(attempts, 2);
});

test("省流量或极慢网络不进行推测下载", async (t) => {
  const descriptor = Object.getOwnPropertyDescriptor(navigator, "connection");
  t.after(() => {
    if (descriptor) Object.defineProperty(navigator, "connection", descriptor);
    else delete navigator.connection;
  });
  const loader = t.mock.method(warmup.workspaceLoaders, "sync", () => Promise.resolve({}));
  for (const connection of [{ saveData: true }, { effectiveType: "2g" }, { effectiveType: "slow-2g" }]) {
    Object.defineProperty(navigator, "connection", { value: connection, configurable: true });
    assert.equal(await warmup.prefetchWorkspace("sync"), false);
  }
  assert.equal(loader.mock.callCount(), 0);
});

function liveClock() {
  let time = 0,
    counter = 0,
    visible = true,
    editing = false;
  const timers = new Map(),
    listeners = new Set();
  const environment = {
    available: () => visible,
    editing: () => editing,
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    later: (callback, delay) => {
      const id = ++counter;
      timers.set(id, { at: time + delay, callback });
      return id;
    },
    cancel: (id) => timers.delete(id),
    now: () => time,
  };
  return {
    environment,
    timers,
    listeners,
    wake: () => listeners.forEach((listener) => listener()),
    hide: (value) => {
      visible = !value;
    },
    edit: (value) => {
      editing = value;
    },
    async advance(delay) {
      time += delay;
      for (const [id, timer] of [...timers])
        if (timer.at <= time) {
          timers.delete(id);
          timer.callback();
        }
      for (let count = 0; count < 8; count++) await Promise.resolve();
    },
  };
}

test("自动查询串行执行，恢复可见事件合并，隐藏与卸载取消过期读取", async () => {
  const clock = liveClock(),
    calls = [],
    received = [];
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    read: (signal) => new Promise((resolve) => calls.push({ signal, resolve })),
    receive: (value) => received.push(value),
    fail: () => assert.fail("不应失败"),
  });
  assert.equal(calls.length, 1);
  for (let count = 0; count < 20; count++) clock.wake();
  await clock.advance(10000);
  assert.equal(calls.length, 1);
  calls[0].resolve("initial");
  await clock.advance(0);
  assert.deepEqual(received, ["initial"]);
  await clock.advance(5000);
  assert.equal(calls.length, 2);
  clock.hide(true);
  clock.wake();
  assert.equal(calls[1].signal.aborted, true);
  calls[1].resolve("stale");
  await clock.advance(0);
  assert.deepEqual(received, ["initial"]);
  await clock.advance(60000);
  assert.equal(calls.length, 2);
  clock.hide(false);
  for (let count = 0; count < 20; count++) clock.wake();
  await clock.advance(250);
  assert.equal(calls.length, 3);
  control.stop();
  assert.equal(calls[2].signal.aborted, true);
  calls[2].resolve("unmounted");
  await clock.advance(10000);
  assert.deepEqual(received, ["initial"]);
  assert.equal(clock.timers.size, 0);
  assert.equal(clock.listeners.size, 0);
});

test("可见页面的普通焦点或输入事件不会加快轮询", async () => {
  const clock = liveClock();
  let calls = 0;
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    interval: () => 15000,
    read: async () => ++calls,
    receive: () => {},
    fail: () => assert.fail("不应失败"),
  });
  await clock.advance(0);
  for (let second = 0; second < 14; second++) {
    clock.wake();
    await clock.advance(1000);
  }
  assert.equal(calls, 1);
  await clock.advance(1000);
  assert.equal(calls, 2);
  control.stop();
});

test("编辑和审核期间不发送或应用后台查询，退出操作后恢复", async () => {
  const clock = liveClock(),
    received = [],
    calls = [];
  let paused = false;
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    paused: () => paused,
    read: (signal) => new Promise((resolve) => calls.push({ signal, resolve })),
    receive: (value) => received.push(value),
    fail: () => assert.fail("不应失败"),
  });
  calls[0].resolve(1);
  await clock.advance(0);
  clock.edit(true);
  await clock.advance(5000);
  assert.equal(calls.length, 1);
  clock.edit(false);
  clock.wake();
  await clock.advance(250);
  assert.equal(calls.length, 2);
  // 操作在请求期间开始，即使调用方忽略取消信号也不能替换确认依据。
  paused = true;
  calls[1].resolve(2);
  await clock.advance(0);
  assert.deepEqual(received, [1]);
  await clock.advance(10000);
  assert.equal(calls.length, 2);
  paused = false;
  clock.wake();
  await clock.advance(250);
  calls[2].resolve(3);
  await clock.advance(0);
  assert.deepEqual(received, [1, 3]);
  control.stop();
});

test("后台读取失败退避并保留原数据，恢复成功重置间隔，401 停止自动重试", async () => {
  const clock = liveClock(),
    received = [],
    errors = [];
  let attempts = 0;
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    read: async () => {
      attempts++;
      if (attempts === 2 || attempts === 3) throw new Error("network");
      return attempts;
    },
    receive: (value) => received.push(value),
    fail: (error, background) => errors.push({ error, background }),
  });
  await clock.advance(0);
  await clock.advance(5000);
  assert.deepEqual(received, [1]);
  assert.equal(errors[0].background, true);
  await clock.advance(9999);
  assert.equal(attempts, 2);
  await clock.advance(1);
  assert.equal(attempts, 3);
  await clock.advance(20000);
  assert.deepEqual(received, [1, 4]);
  await clock.advance(5000);
  assert.equal(attempts, 5);
  control.stop();
  let forbiddenCalls = 0;
  const denied = liveQuery.startLiveQuery({
    environment: clock.environment,
    read: async () => {
      forbiddenCalls++;
      throw Object.assign(new Error("请先登录"), { status: 401 });
    },
    receive: () => assert.fail("不应成功"),
    fail: () => {},
  });
  await clock.advance(0);
  clock.wake();
  await clock.advance(60000);
  assert.equal(forbiddenCalls, 1);
  denied.stop();
});

test("初始离线或不可见时不发送查询，回到页面后首次读取", async () => {
  const clock = liveClock();
  clock.hide(true);
  let calls = 0;
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    read: async () => ++calls,
    receive: () => {},
    fail: () => {},
  });
  await clock.advance(60000);
  assert.equal(calls, 0);
  clock.hide(false);
  clock.wake();
  await clock.advance(250);
  assert.equal(calls, 1);
  control.stop();
});

test("查询超时取消并报告真实失败，失败退避不会被聚焦事件绕过", async () => {
  const clock = liveClock(),
    failures = [];
  let calls = 0;
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    read: (signal) => {
      calls++;
      return new Promise((_, reject) => signal.addEventListener("abort", () => reject(new Error("aborted"))));
    },
    receive: () => assert.fail("不应成功"),
    fail: (error) => failures.push(error.message),
  });
  await clock.advance(30000);
  assert.match(failures[0], /超时/);
  for (let count = 0; count < 10; count++) clock.wake();
  await clock.advance(9999);
  assert.equal(calls, 1);
  await clock.advance(1);
  assert.equal(calls, 2);
  control.stop();
  await clock.advance(0);
  assert.equal(clock.timers.size, 0);
});

test("后台任务间隔可动态调整，暂停状态有反馈，停止后释放计时器", async () => {
  const clock = liveClock(),
    pauses = [];
  let calls = 0,
    interval = 2000;
  const control = liveQuery.startLiveQuery({
    environment: clock.environment,
    interval: () => interval,
    read: async () => ++calls,
    receive: () => {
      if (calls === 2) interval = 15000;
    },
    fail: () => {},
    onPause: (value) => pauses.push(value),
  });
  await clock.advance(0);
  await clock.advance(2000);
  assert.equal(calls, 2);
  await clock.advance(14999);
  assert.equal(calls, 2);
  await clock.advance(1);
  assert.equal(calls, 3);
  clock.edit(true);
  clock.wake();
  assert.equal(pauses.at(-1), true);
  clock.edit(false);
  clock.wake();
  await clock.advance(1000);
  assert.equal(pauses.at(-1), false);
  control.stop();
  assert.equal(clock.timers.size, 0);
});

test("自动刷新只提示读取失败，正常编辑暂停不显示提示", async () => {
  const { LiveRefreshNotice } = await server.ssrLoadModule("/src/shared/components/ui/LiveRefreshNotice.tsx");
  assert.equal(renderToStaticMarkup(createElement(LiveRefreshNotice, {})), "");
  const paused = renderToStaticMarkup(createElement(LiveRefreshNotice, { paused: true }));
  assert.equal(paused, "");
  const error = renderToStaticMarkup(
    createElement(LiveRefreshNotice, { error: "自动刷新失败，保留上次数据" }),
  );
  assert.match(error, /保留上次数据/);
  assert.doesNotMatch(error, /编辑或确认/);
});
