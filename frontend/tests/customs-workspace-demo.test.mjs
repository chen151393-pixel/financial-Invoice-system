import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server,
  query,
  CustomsPage,
  Suppliers,
  SupplierConfig,
  supplierData,
  Followup,
  Recovery,
  Writeback,
  demoNavigation,
  DemoWorkspace,
  SessionContext,
  DemoState;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  ({ queryCustomsDemo: query } = await server.ssrLoadModule("/src/modules/review/demo/customs-demo-data.ts"));
  ({ CustomsWorkspaceDemoPage: CustomsPage } = await server.ssrLoadModule(
    "/src/modules/review/demo/CustomsWorkspaceDemoPage.tsx",
  ));
  ({ BusinessSuppliersDemo: Suppliers } = await server.ssrLoadModule(
    "/src/modules/task/demo/BusinessSuppliersDemo.tsx",
  ));
  ({ SupplierConfigurationDemo: SupplierConfig } = await server.ssrLoadModule(
    "/src/modules/task/demo/SupplierConfigurationDemo.tsx",
  ));
  supplierData = await server.ssrLoadModule("/src/modules/task/demo/business-suppliers-demo-data.ts");
  ({ BusinessFollowupDemo: Followup } = await server.ssrLoadModule(
    "/src/modules/task/demo/BusinessFollowupDemo.tsx",
  ));
  ({ BusinessRecoveryDemo: Recovery } = await server.ssrLoadModule(
    "/src/modules/task/demo/BusinessRecoveryDemo.tsx",
  ));
  ({ BusinessWritebackDemo: Writeback } = await server.ssrLoadModule(
    "/src/modules/writeback/demo/BusinessWritebackDemo.tsx",
  ));
  demoNavigation = await server.ssrLoadModule("/src/app/procurement-demo-navigation.ts");
  ({ default: DemoWorkspace } = await server.ssrLoadModule("/src/app/CustomsDemoWorkspacePage.tsx"));
  ({ SessionContext } = await server.ssrLoadModule("/src/modules/identity/session-context.ts"));
  ({ ProcurementDemoState: DemoState } = await server.ssrLoadModule("/src/app/ProcurementDemoState.tsx"));
});
after(async () => server?.close());

const request = (overrides = {}) => ({
  businessLine: "ecommerce",
  keyword: "",
  company: "",
  status: "all",
  page: 1,
  pageSize: 5,
  ...overrides,
});

test("电商示例独立分页，外贸来源不进入电商范围，两侧缺失分别可查", () => {
  const first = query(request());
  assert.equal(first.total, 7);
  assert.equal(first.pages, 2);
  assert.equal(first.items.length, 5);
  assert.ok(first.items.every((row) => row.businessLine === "ecommerce"));
  assert.equal(query(request({ page: 2 })).items.length, 2);
  const trade = query(request({ businessLine: "trade" }));
  assert.equal(trade.total, 3);
  assert.ok(trade.items.every((row) => row.businessLine === "trade"));
  for (const status of ["waiting_receipt", "waiting_source"]) {
    const result = query(request({ status }));
    assert.equal(result.total, 1);
    assert.equal(result.items[0].status, status);
    assert.equal(result.items[0].lines.length, 1);
  }
});

test("抬头和关键词与状态取交集，概况不随状态分页重复累计", () => {
  const result = query(request({ keyword: "008", company: "远舟贸易有限公司", status: "different" }));
  assert.equal(result.total, 1);
  assert.equal(result.items[0].sourceNo, "EC-20261206-0086");
  assert.equal(result.counts.all, 2);
  assert.equal(result.counts.waiting_receipt, 1);
  assert.equal(query(request({ keyword: "not-found" })).total, 0);
  assert.equal(query(request({ status: "approved" })).items[0].approved, true);
});

test("电商报关页无采购和财务核对字段，预置差异直接展示且没有可提交业务按钮", () => {
  const html = renderToStaticMarkup(createElement(CustomsPage, { businessLine: "ecommerce" }));
  assert.match(html, /电商来源报关数据/);
  assert.match(html, /来源 100 件，海关回传 98 件，相差 2 件/);
  assert.match(html, /海关回传/);
  assert.match(html, /前端|样例|演示/);
  assert.doesNotMatch(html, /母采购|子采购|采购单价|财务核对|待补采购|开票已放行/);
  assert.doesNotMatch(html, /<button(?![^>]*disabled)[^>]*>[^<]*(?:提交审核|上传并后台导入|拉取报关数据)/);
});

test("加载、空和失败状态与数据表互斥，失败提供恢复入口", () => {
  for (const state of ["loading", "empty", "error"]) {
    const html = renderToStaticMarkup(
      createElement(CustomsPage, { businessLine: "ecommerce", initialState: state }),
    );
    assert.doesNotMatch(html, /<table/);
    assert.doesNotMatch(html, /ui-stat__value/);
    if (state === "loading") assert.match(html, /正在读取报关数据/);
    if (state === "empty") assert.match(html, /当前范围暂无报关数据/);
    if (state === "error") {
      assert.match(html, /role="alert"/);
      assert.match(html, /恢复正常样例/);
    }
  }
});

test("同一供应商同一抬头的负责人和开票群随业务线隔离，缺群不借外贸群", () => {
  const ecommerce = renderToStaticMarkup(createElement(Suppliers, { businessLine: "ecommerce" }));
  const trade = renderToStaticMarkup(createElement(Suppliers, { businessLine: "trade" }));
  for (const html of [ecommerce, trade]) assert.match(html, /禾木家居用品有限公司/);
  assert.match(ecommerce, /李采购（示例）/);
  assert.match(ecommerce, /禾木家居 · 电商开票群/);
  assert.match(ecommerce, /尚未配置电商开票群/);
  assert.doesNotMatch(ecommerce, /张采购（示例）|禾木家居 · 外贸开票群/);
  assert.match(trade, /张采购（示例）/);
  assert.match(trade, /禾木家居 · 外贸开票群/);
  assert.doesNotMatch(trade, /李采购（示例）/);
});

test("演练配置只改变当前抬头负责人，供应商群与通知设置同线共享且不改外贸", () => {
  const { supplierExamples, applySupplierDemo } = supplierData;
  const rows = [...supplierExamples.ecommerce, ...supplierExamples.trade];
  const original = structuredClone(rows);
  const result = applySupplierDemo(rows, rows[0], {
    ownerId: "demo-member-lin",
    groupId: "",
    notifyEnabled: false,
  });
  assert.equal(result[0].ownerId, "demo-member-lin");
  assert.equal(result[1].ownerId, rows[1].ownerId);
  assert.equal(result[0].notifyEnabled, false);
  assert.equal(result[1].notifyEnabled, false);
  assert.equal(result[0].groupId, "");
  assert.equal(result[1].groupId, "");
  assert.deepEqual(result.slice(2), rows.slice(2));
  assert.deepEqual(rows, original);
});

test("关闭演练通知保留已绑定群，不跨线兜底", () => {
  const { supplierExamples, applySupplierDemo, groupName } = supplierData;
  const target = supplierExamples.ecommerce[0];
  const changed = applySupplierDemo(supplierExamples.ecommerce, target, {
    ownerId: target.ownerId,
    groupId: target.groupId,
    notifyEnabled: false,
  });
  assert.equal(changed[0].groupId, target.groupId);
  assert.equal(changed[1].notifyEnabled, false);
  assert.equal(groupName(changed[0]), "禾木家居 · 电商开票群");
  assert.equal(groupName(supplierExamples.ecommerce[2]), "尚未配置电商开票群");
});

test("配置表单明确通知作用范围，群值使用示例 ID，应用按钮不表示真实发送", () => {
  const row = supplierData.supplierExamples.ecommerce[0];
  const html = renderToStaticMarkup(
    createElement(SupplierConfig, {
      record: row,
      companyNames: ["澄川进出口有限公司", "远舟贸易有限公司"],
      onApply() {},
      onClose() {},
    }),
  );
  assert.match(html, /采购负责人/);
  assert.match(html, /通知供应商开票/);
  assert.match(html, /对应企微开票群/);
  assert.match(html, /value="DEMO-CHAT-HEMU-EC"/);
  assert.match(html, /全部抬头/);
  assert.match(html, /应用到本页示例/);
  assert.match(html, /不保存到业务系统，不发送企微消息/);
  assert.doesNotMatch(html, /DEMO-CHAT-HEMU-TRADE|发送成功|保存成功/);
});

test("采购其他示例页有独立地址和所属权限，切换业务线保留当前页面", () => {
  const expected = {
    followup: ["/tasks/business-demo", "invoice-followup"],
    recovery: ["/invoice-recovery/business-demo", "invoice-recovery"],
    suppliers: ["/suppliers/business-demo", "supplier-profiles"],
    writeback: ["/writeback/business-demo", "writeback"],
  };
  for (const [panel, [path, view]] of Object.entries(expected)) {
    assert.equal(demoNavigation.procurementDemoPanel(path).view, view);
    assert.equal(demoNavigation.procurementDemoPath(panel, "ecommerce"), `${path}?businessLine=ecommerce`);
    assert.equal(demoNavigation.procurementDemoPath(panel, "trade"), `${path}?businessLine=trade`);
  }
  assert.equal(demoNavigation.legacyProcurementDemoPanel("suppliers"), "suppliers");
  assert.equal(demoNavigation.legacyProcurementDemoPanel("unknown"), undefined);
});

test("电商跟进、应收、回写不假造采购依据、金额及 NS 目标", () => {
  const followup = renderToStaticMarkup(
    createElement(Followup, { businessLine: "ecommerce", onConfigure() {} }),
  );
  const recovery = renderToStaticMarkup(
    createElement(Recovery, { businessLine: "ecommerce", onFollowup() {} }),
  );
  const writeback = renderToStaticMarkup(createElement(Writeback, { businessLine: "ecommerce" }));
  assert.match(followup, /不代表已生成开票任务/);
  assert.match(followup, /待明确开票依据/);
  assert.match(recovery, /未知金额不按零元展示/);
  assert.match(recovery, /月份口径待明确/);
  assert.match(writeback, /待明确回写对象/);
  for (const html of [followup, recovery, writeback])
    assert.doesNotMatch(html, /母采购|子采购|CD-DEMO|DEMO-BILL|DEMO-INVOICE|0\.00 元/);
});

test("应收示例的外贸值保留为虚构样例，电商不继承这些金额和回收率", () => {
  const trade = renderToStaticMarkup(createElement(Recovery, { businessLine: "trade", onFollowup() {} }));
  const ecommerce = renderToStaticMarkup(
    createElement(Recovery, { businessLine: "ecommerce", onFollowup() {} }),
  );
  assert.match(trade, /20,400\.00 元/);
  assert.match(trade, /50%/);
  assert.match(trade, /固定虚构样例/);
  assert.doesNotMatch(ecommerce, /20,400|15,200|50%/);
});

test("独立采购路由正确装配示例页，不加载正式任务或回写列表", () => {
  const pages = ["customs-match", "invoice-followup", "invoice-recovery", "supplier-profiles", "writeback"];
  for (const panel of ["followup", "recovery", "suppliers", "writeback"]) {
    const html = renderToStaticMarkup(
      createElement(
        MemoryRouter,
        { initialEntries: [demoNavigation.procurementDemoPath(panel, "ecommerce")] },
        createElement(
          SessionContext,
          {
            value: { phase: "ready", user: { name: "演示用户", roles: [], pages }, signOut: async () => {} },
          },
          createElement(DemoWorkspace),
        ),
      ),
    );
    assert.match(html, /页面示例 · 全部为虚构数据/);
    assert.match(html, /电商工作区/);
    assert.match(html, /aria-current="page"/);
    assert.doesNotMatch(html, /财务核对|CD-DEMO|DEMO-BILL/);
  }
});

test("新增示例的加载、失败和空状态不保留正常业务内容", () => {
  for (const state of ["loading", "empty", "error"]) {
    const html = renderToStaticMarkup(
      createElement(
        DemoState,
        { label: "应收看板", initialState: state },
        createElement("strong", null, "不应显示的正常清单"),
      ),
    );
    assert.doesNotMatch(html, /不应显示的正常清单/);
    assert.match(html, /演示/);
  }
});
