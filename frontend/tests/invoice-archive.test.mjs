import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server, Table, api, paths;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  ({ InvoiceArchiveTable: Table } = await server.ssrLoadModule(
    "/src/modules/matching/components/InvoiceArchiveTable.tsx",
  ));
  api = await server.ssrLoadModule("/src/modules/matching/api/invoice-archive-api.ts");
  ({ paths } = await server.ssrLoadModule("/src/app/paths.ts"));
});
after(async () => {
  await server?.close();
});

const row = (patch = {}) => ({
  id: "3",
  invoiceId: "7",
  number: "26000000000000000007",
  seller: "供应商甲",
  date: "2026-12-20",
  state: "failed",
  stateLabel: "归档失败",
  attempts: 1,
  reason: "柠檬云暂无原件附件",
  nextAttemptAt: null,
  updatedAt: "2026-12-27T02:00:00Z",
  retry: { allowed: true, reason: "立即重新下载并归档" },
  ...patch,
});
const render = (rows, retrying = "") =>
  renderToStaticMarkup(
    createElement(MemoryRouter, null, createElement(Table, { rows, retrying, onRetry() {} })),
  );

test("失败任务展示原因、北京时间和可用的重新归档按钮", () => {
  const html = render([row()]);
  assert.match(html, /href="\/matching\/7"/);
  assert.match(html, /归档失败/);
  assert.match(html, /柠檬云暂无原件附件/);
  assert.match(html, /2026-12-27 10:00/);
  assert.match(html, /不再自动重试/);
  assert.doesNotMatch(html, /disabled=""/);
});

test("等待重试显示下次时间；不允许时禁用并展示后端原因", () => {
  const html = render([
    row({
      state: "retrying",
      stateLabel: "等待重试",
      nextAttemptAt: "2026-12-27T03:00:00Z",
      retry: { allowed: false, reason: "自动归档未开启" },
    }),
  ]);
  assert.match(html, /下次 2026-12-27 11:00/);
  assert.match(html, /disabled=""[^>]*>重新归档/);
  assert.match(html, /自动归档未开启/);
});

test("提交期间禁用全部重新归档按钮", () => {
  const html = render([row(), row({ id: "4" })], "3");
  assert.equal(html.match(/disabled=""/g).length, 2);
  assert.match(html, /提交中…/);
});

test("列表与重新归档使用后端接口", async () => {
  const calls = [];
  const original = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push([init.method, String(url), init.body]);
    return new Response("{}", { headers: { "content-type": "application/json" } });
  };
  try {
    await api.getInvoiceArchives({ state: "retrying", page: 2, pageSize: 20 });
    await api.retryInvoiceArchive("3");
  } finally {
    globalThis.fetch = original;
  }
  assert.deepEqual(calls, [
    ["GET", "/api/matching/invoice-archives?state=retrying&page=2&pageSize=20", undefined],
    ["POST", "/api/matching/invoice-archives/3/retry", "{}"],
  ]);
  assert.equal(paths.matchingArchives, "/matching/archives");
});
