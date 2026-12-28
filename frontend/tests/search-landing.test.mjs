import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, landing, landingNode, elsewhere, Notice;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  landing = await server.ssrLoadModule("/src/shared/hooks/useSearchLanding.ts");
  ({ landingNode } = await server.ssrLoadModule("/src/modules/task/hooks/board-landing.ts"));
  elsewhere = await server.ssrLoadModule("/src/modules/task/components/RecoveryElsewhere.tsx");
  ({ SearchLandingNotice: Notice } = await server.ssrLoadModule(
    "/src/shared/components/ui/SearchLandingNotice.tsx",
  ));
});
after(async () => {
  await server?.close();
});

test("当前状态为空而全部有结果时才切到全部", () => {
  assert.equal(landing.landsOnAll("pending", "all", 0, 3), "all");
  assert.equal(landing.landsOnAll("pending", "all", 1, 3), null);
  assert.equal(landing.landsOnAll("pending", "all", 0, 0), null);
  assert.equal(landing.landsOnAll("all", "all", 0, 0), null);
  // NS 回写以空串表示全部
  assert.equal(landing.landsOnAll("pending", "", 0, 3), "");
  assert.equal(landing.hasCriteria({ a: " ", b: "", c: undefined }), false);
  assert.equal(landing.hasCriteria({ a: "", b: "沧州" }), true);
});

test("开票跟进先切到全部进行中，只有已完成任务时切到已完成", () => {
  const board = (openTotal, done, total = 0) => ({ total, openTotal, nodes: [{ key: "done", count: done }] });
  const query = { node: "notification", stage: "" };
  assert.equal(landingNode(query, board(2, 5)), "");
  assert.equal(landingNode(query, board(0, 5)), "done");
  assert.equal(landingNode({ node: "", stage: "" }, board(0, 1)), "done");
  assert.equal(landingNode({ node: "done", stage: "" }, board(2, 0)), "");
  assert.equal(landingNode(query, board(0, 0)), null);
  assert.equal(landingNode(query, board(2, 5, 1)), null);
  // 业务状态范围内不限节点的列表已包含已完成任务
  assert.equal(landingNode({ node: "notification", stage: "completed" }, board(0, 5)), "");
  assert.equal(landingNode({ node: "", stage: "completed" }, board(0, 5)), null);
});

test("应收清单为空时只提示其他卡片或月份，由用户点击切换", () => {
  const query = { month: "", view: "outstanding", supplierName: "贺稳", page: 2 };
  const board = (here, matchedTasks, month = "2026-12") => ({
    month,
    monthLabel: "12月出口",
    matchedTasks,
    cards: { due: { tasks: here } },
  });
  assert.deepEqual(elsewhere.tasksElsewhere(board(1, 4), query), { here: 1, months: 4 });
  assert.deepEqual(elsewhere.tasksElsewhere(board(0, 4), query), { here: 0, months: 4 });
  assert.deepEqual(elsewhere.tasksElsewhere(board(2, 2), query), { here: 2, months: 0 });
  assert.deepEqual(elsewhere.tasksElsewhere(board(2, 2, "all"), query), { here: 2, months: 0 });
  assert.equal(elsewhere.tasksElsewhere(board(0, 0), query), null);
  assert.equal(elsewhere.tasksElsewhere(board(0, undefined), query), null);
  assert.equal(elsewhere.tasksElsewhere(board(1, 4), { ...query, supplierName: "" }), null);
  const html = renderToStaticMarkup(
    createElement(elsewhere.RecoveryElsewhere, {
      board: board(1, 4),
      found: { here: 1, months: 4 },
      query,
      busy: false,
      onSearch() {},
    }),
  );
  assert.match(html, /查看12月出口应收回（1 个）/);
  assert.match(html, /查看全部月份（4 个）/);
});

test("切换说明写明原卡片和当前卡片", () => {
  const html = renderToStaticMarkup(
    createElement(Notice, { from: "待审核", to: "全部报关单", subject: "报关单" }),
  );
  assert.match(html, /role="status"/);
  assert.match(html, /「待审核」中没有符合当前条件的报关单，已切换到「全部报关单」。/);
});
