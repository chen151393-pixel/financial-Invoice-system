import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server, Records, api;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  ({ SyncRecords: Records } = await server.ssrLoadModule("/src/modules/sync/components/SyncRecords.tsx"));
  api = await server.ssrLoadModule("/src/modules/sync/api/history-api.ts");
});
after(async () => {
  await server?.close();
});

const render = (props) =>
  renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Records, props)));
const common = {
  phase: "completed",
  label: "已完成",
  trigger: "schedule",
  finishedAt: "2026-11-16T18:01:00Z",
  message: "",
  created: 0,
  updated: 0,
  failed: 0,
};
const lemon = {
  ...common,
  requestId: "lemon-batch",
  source: "lemon",
  sourceLabel: "柠檬云发票",
  recordType: "lemon",
  kindLabel: "进项发票",
  rangeLabel: "开票日期",
  businessTypes: ["采购固定资产", "采购支出"],
  startDate: "2026-11-08",
  endDate: "2026-11-17",
  createdAt: "2026-11-16T18:00:00Z",
  fetched: 54,
};
const ns = {
  ...common,
  requestId: "ns-batch",
  source: "ns",
  sourceLabel: "NetSuite",
  recordType: "plan",
  kind: "customs-declarations",
  kindLabel: "报关单",
  rangeLabel: "创建日期",
  startDate: "2026-10-19",
  endDate: "2026-11-17",
  createdAt: "2026-11-16T17:59:00Z",
  fetched: 58,
  failed: 1,
};
const logistics = {
  ...common,
  requestId: "logistics-job",
  source: "logistics",
  sourceLabel: "物流系统",
  recordType: "logistics",
  kindLabel: "当前资料",
  rangeLabel: "柜号",
  containerNo: "BR-001",
  protocolLabel: "两表最终版",
  pages: 2,
  missing: 1,
  startDate: null,
  endDate: null,
  createdAt: "2026-11-16T18:02:00Z",
  fetched: 37,
};
const state = {
  data: { items: [lemon, ns], counts: { completed: 2 }, total: 2, pages: 1, page: 1, pageSize: 20 },
  phase: "",
  source: "",
  error: "",
  refresh() {},
  change() {},
};

test("合并记录按后端顺序展示 NS 与柠檬云，并各自进入原详情页", () => {
  const html = render({ state });
  assert.match(html, /同步执行记录/);
  assert.match(html, /按执行时间倒序/);
  assert.ok(html.indexOf("lemon-batch") < html.indexOf("ns-batch"), "保持后端给出的执行时间倒序");
  assert.match(html, /开票日期 · 采购固定资产、采购支出/);
  assert.match(html, /创建日期/);
  assert.match(html, /href="\/sync\/batches\/lemon-batch"/);
  assert.match(html, /href="\/sync\/ns\/batches\/ns-batch"/);
  assert.match(html, /全部来源/);
  assert.match(html, /已完成 2/);
});

test("全部来源包含物流作业：显示柜号与对账结果，进入物流工作区", () => {
  const html = render({
    state: {
      ...state,
      data: { ...state.data, items: [logistics, lemon, ns], total: 3 },
    },
  });
  assert.match(html, /物流系统/);
  assert.match(html, /BR-001/);
  assert.match(html, /两表最终版 · 消失 1/);
  assert.match(html, /进入物流同步/);
  assert.match(html, /href="\/sync\/logistics"/);
  assert.ok(html.indexOf("logistics-job") < html.indexOf("lemon-batch"), "物流按后端时间顺序排在最前");
});

test("来源下拉的全部真正覆盖三来源", () => {
  const html = render({ state });
  assert.match(html, /<option value=""[^>]*>全部来源<\/option>/);
  assert.match(html, /<option value="logistics"[^>]*>物流系统<\/option>/);
  assert.doesNotMatch(html, /全部来源（NS、柠檬云）/);
});

test("合并记录覆盖加载、错误与空结果", () => {
  assert.match(render({ state: { ...state, data: null } }), /正在读取执行记录/);
  assert.match(render({ state: { ...state, data: null, error: "服务暂时不可用" } }), /执行记录读取失败/);
  assert.match(
    render({ state: { ...state, data: { ...state.data, items: [], total: 0, counts: {} } } }),
    /当前条件下没有执行记录/,
  );
});

test("物流来源读取独立真实记录，不混入其他平台的记录、统计或旧错误", () => {
  const html = render({ state: { ...state, source: "logistics", error: "旧来源错误" } });
  assert.match(html, /物流系统同步执行记录/);
  assert.match(html, /正在读取物流执行记录/);
  assert.doesNotMatch(html, /同步接口尚未接入/);
  assert.match(html, /手动与定时统一记录/);
  assert.match(html, /<select[^>]*disabled=""/);
  assert.match(html, /<button[^>]*disabled=""[^>]*>刷新记录/);
  assert.doesNotMatch(html, /lemon-batch|ns-batch|已完成 2|旧来源错误|正在读取执行记录/);
});

test("合并记录接口把筛选交给后端", async () => {
  const calls = [];
  const original = globalThis.fetch;
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    return new Response(JSON.stringify({ items: [] }), { headers: { "content-type": "application/json" } });
  };
  try {
    await api.listSyncRecords(2, "failed", "lemon");
  } finally {
    globalThis.fetch = original;
  }
  assert.match(calls[0], /\/api\/sync\/batches\?page=2&pageSize=20&phase=failed&source=lemon/);
});
