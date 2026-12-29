import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server, Table, api;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  ({ MatchStatusTable: Table } = await server.ssrLoadModule(
    "/src/modules/matching/components/MatchStatusTable.tsx",
  ));
  api = await server.ssrLoadModule("/src/modules/matching/api/index.ts");
});
after(async () => {
  await server?.close();
});

test("未生成建议 / 已审核通过列表展示后端状态并进入比对详情", () => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(Table, {
        rows: [
          {
            id: "7",
            number: "26000000000000000007",
            date: "2026-11-09",
            seller: "供应商甲",
            buyerTitle: "采购公司甲",
            currency: "CNY",
            gross: "100.00",
          },
          { id: "8", number: "26000000000000000008", seller: "供应商乙", buyerTitle: null, currency: "CNY" },
        ],
        summaries: [
          { invoiceId: "7", status: "confirmed", label: "已匹配", tier: null, proposed: 0, confirmed: 2 },
        ],
      }),
    ),
  );
  assert.match(html, /26000000000000000007/);
  assert.match(html, /100.00 CNY/);
  assert.match(html, /已匹配/);
  assert.match(html, /购买方抬头/);
  assert.match(html, /采购公司甲/);
  assert.match(html, /未提供/);
  assert.match(html, /href="\/matching\/7"/);
});

test("审核队列把视图与置信度分段交给后端", async () => {
  const calls = [];
  const original = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), body: JSON.parse(init.body) });
    return new Response(JSON.stringify({ rows: [] }), { headers: { "content-type": "application/json" } });
  };
  try {
    await api.getMatchingQueue({
      tier: "high",
      view: "auto",
      anomaly: "all",
      supplierId: "",
      invoiceNo: "",
      supplierName: "",
      buyer: "采购公司甲",
      invoiceFrom: "",
      invoiceTo: "",
      page: 1,
      pageSize: 20,
    });
  } finally {
    globalThis.fetch = original;
  }
  assert.match(calls[0].url, /\/api\/matching\/invoice-queue\/query/);
  assert.equal(calls[0].body.view, "auto");
  assert.equal(calls[0].body.tier, "high");
  assert.equal(calls[0].body.buyer, "采购公司甲");
  assert.equal(calls[0].body.invoiceFrom, null);
});

test("查询后没有待审核但有未生成建议时切换卡片，范围不一致时不切换", async () => {
  const { landsOnUnsuggested } = await server.ssrLoadModule("/src/modules/matching/pages/queue-landing.ts");
  const query = {
    anomaly: "all",
    invoiceNo: "",
    supplierName: "供应商甲",
    buyer: "",
    invoiceFrom: "",
    invoiceTo: "",
  };
  assert.equal(landsOnUnsuggested(query, 0, 1), true);
  assert.equal(landsOnUnsuggested({ ...query, supplierName: "", invoiceNo: "2600" }, 0, 1), true);
  assert.equal(landsOnUnsuggested({ ...query, supplierName: "", buyer: "采购公司甲" }, 0, 1), true);
  // 仍有待审核，或两边都没有结果
  assert.equal(landsOnUnsuggested(query, 2, 1), false);
  assert.equal(landsOnUnsuggested(query, 0, 0), false);
  // 没有填写条件（清除）
  assert.equal(landsOnUnsuggested({ ...query, supplierName: " " }, 0, 1), false);
  // 多条条件和建议类型不作用于匹配状态列表，张数不是同一范围
  assert.equal(landsOnUnsuggested({ ...query, supplierName: "供应商甲，供应商乙" }, 0, 1), false);
  assert.equal(landsOnUnsuggested({ ...query, anomaly: "abnormal" }, 0, 1), false);
});
