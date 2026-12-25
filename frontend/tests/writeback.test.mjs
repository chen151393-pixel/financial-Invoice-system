import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server, api, Content, Form, Stats, StateBadge, readTaskQuery, Search, ParentNumbers;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  api = await server.ssrLoadModule("/src/modules/writeback/api.ts");
  ({ TaskContent: Content } = await server.ssrLoadModule(
    "/src/modules/writeback/pages/WritebackRequestPage.tsx",
  ));
  ({ PlanForm: Form } = await server.ssrLoadModule("/src/modules/writeback/components/PlanForm.tsx"));
  ({ WritebackStats: Stats } = await server.ssrLoadModule(
    "/src/modules/writeback/components/WritebackStats.tsx",
  ));
  ({ WritebackStateBadge: StateBadge } = await server.ssrLoadModule(
    "/src/modules/writeback/components/WritebackStateBadge.tsx",
  ));
  ({ readTaskQuery } = await server.ssrLoadModule("/src/modules/writeback/hooks/useWritebackList.ts"));
  ({ WritebackSearch: Search } = await server.ssrLoadModule(
    "/src/modules/writeback/components/WritebackSearch.tsx",
  ));
  ({ ParentOrderNumbers: ParentNumbers } = await server.ssrLoadModule(
    "/src/modules/writeback/components/ParentOrderNumbers.tsx",
  ));
});
after(async () => {
  await server?.close();
});

test("回写业务归属随状态和分页发送，页面不自行筛选结果", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    urls.push(String(url));
    return Response.json({ items: [], total: 0 });
  });
  for (const businessLine of ["all", "trade", "ecommerce"]) {
    const query = readTaskQuery(new URLSearchParams({ businessLine, group: "attention", page: "2" }));
    await api.listTasks(query);
    const sent = new URL(urls.at(-1), "http://localhost").searchParams;
    assert.equal(sent.get("businessLine"), businessLine);
    assert.equal(sent.get("group"), "attention");
    assert.equal(sent.get("page"), "2");
  }
});
const render = (component, props) =>
  renderToStaticMarkup(createElement(MemoryRouter, null, createElement(component, props)));

test("回写概况展示后端计数并保持当前分组，徽标区分完成与阻塞", () => {
  const html = render(Stats, {
    counts: { all: 37, pending: 20, executing: 2, applied: 10, attention: 4, stale: 1 },
    selected: "attention",
    onSelect() {},
  });
  assert.equal((html.match(/aria-pressed="true"/g) || []).length, 1);
  for (const value of ["20 张", "2 张", "10 张", "4 张", "需处理", "回写中"]) assert.ok(html.includes(value));
  assert.match(html, /包含本次回写、同号已有登记及人工核实/);
  assert.doesNotMatch(html, /同号冲突/);
  assert.match(
    render(StateBadge, { task: { state: "applied", stateLabel: "NS 已登记" } }),
    /data-tone="success"/,
  );
  assert.match(
    render(StateBadge, { task: { state: "conflict", stateLabel: "NS 已有同号登记" } }),
    /data-tone="success"/,
  );
  assert.match(
    render(StateBadge, { task: { state: "blocked", stateLabel: "待处理" } }),
    /data-tone="danger"/,
  );
});

test("回写筛选从网址恢复关键词、分组与分页，非法分页使用默认值", () => {
  assert.deepEqual(
    readTaskQuery(
      new URLSearchParams(
        "keyword=旧词&taskNo=NSWB-1&invoiceNo=2601&supplierName=供应商&parentOrderNo=PO-100&group=attention&state=unknown&page=2&pageSize=50",
      ),
    ),
    {
      businessLine: "all",
      keyword: "旧词",
      taskNo: "NSWB-1",
      invoiceNo: "2601",
      supplierName: "供应商",
      parentOrderNo: "PO-100",
      group: "attention",
      state: "unknown",
      page: 2,
      pageSize: 50,
    },
  );
  assert.deepEqual(readTaskQuery(new URLSearchParams("group=other&page=-2&pageSize=999")), {
    businessLine: "all",
    keyword: "",
    taskNo: "",
    invoiceNo: "",
    supplierName: "",
    parentOrderNo: "",
    group: "",
    state: "",
    page: 1,
    pageSize: 20,
  });
});
test("回写查询拆成四个输入，母采购单多条完整展示且不使用模拟默认值", () => {
  const query = readTaskQuery(
    new URLSearchParams("taskNo=NSWB-1&invoiceNo=2601&supplierName=供应商&parentOrderNo=PO-100"),
  );
  const html = render(Search, { query, states: [], busy: false, onSearch() {}, onReset() {} });
  assert.equal((html.match(/type="search"/g) || []).length, 4);
  for (const value of ["NSWB-1", "2601", "供应商", "PO-100"]) assert.ok(html.includes(`value="${value}"`));
  assert.doesNotMatch(html, /输入任务号、发票号码或供应商/);
  const parents = render(ParentNumbers, {
    task: {
      parentOrders: [
        { id: "100", number: "PO-100" },
        { id: "200", number: "PO-200" },
      ],
    },
  });
  assert.match(parents, /PO-100/);
  assert.match(parents, /PO-200/);
  assert.match(render(ParentNumbers, { task: { parentOrders: [] } }), /未记录/);
});
const allocation = {
  allocationId: "1",
  orderNo: "SUB-1",
  parentOrderNo: "PO-1",
  parentOrderId: "100",
  amount: "100.50",
};
const noActions = {
  refresh: false,
  confirm: false,
  confirmPreview: false,
  execute: false,
  resolve: false,
  markNotWritten: false,
};
const request = (changes = {}) => ({
  requestId: "0f8fad5b-d9cb-469f-a165-70867728950e",
  state: "pending",
  invoice: { number: "TEST-INVOICE", date: "2026-10-20", amount: "100.50" },
  preview: [
    {
      billId: "9",
      billNumber: "TEST-BILL",
      purchaseOrderId: "100",
      purchaseOrderNo: "PO-1",
      before: "30.00",
      amount: "100.50",
      after: "130.50",
      available: "970.00",
      detailsTotal: "20.00",
      difference: "10.00",
      consistent: false,
    },
  ],
  needsConfirmation: true,
  confirmedBy: null,
  confirmedAt: null,
  nsRecordId: null,
  sentAt: null,
  finishedAt: null,
  ...changes,
});
// 与后端 billUsage 契约一致：金额、占比与逐张结果都由后端给出。
const usage = (changes = {}) => ({
  billId: "9",
  billNumber: "TEST-BILL",
  purchaseOrderNo: "PO-1",
  subsidiaryName: "上海毅鑫实业有限公司",
  total: "1000.00",
  amount: "100.50",
  before: { billed: "30.00", remaining: "970.00" },
  after: { billed: "130.50", remaining: "869.50" },
  current: { billed: "30.00", remaining: "970.00" },
  beforePercent: "3.00",
  amountPercent: "10.05",
  consistent: true,
  detailsTotal: "30.00",
  difference: "0.00",
  result: "pending",
  resultLabel: "待写入",
  ...changes,
});
const steps = [
  { key: "approved", label: "发票比对通过", state: "done", description: "已生成回写任务" },
  { key: "query", label: "查询 NS 账单", state: "done", description: "查到 1 张账单" },
  { key: "match", label: "匹配账单与金额", state: "current", description: "待人工确认" },
  { key: "write", label: "写入 NS", state: "waiting", description: "" },
];
const handlers = {
  onRefresh() {},
  onConfirm() {},
  onConfirmPreview() {},
  onExecute() {},
  onResolve() {},
};
const task = (changes = {}) => ({
  id: "1",
  taskNo: "NSWB-test",
  invoiceId: "8",
  invoiceNo: "TEST-INVOICE",
  vendorName: "测试供应商",
  amount: "100.50",
  state: "needs_confirmation",
  stateLabel: "待确认账单",
  reason: "归属需要核实",
  revision: 3,
  historical: true,
  updatedAt: "2026-10-28",
  writeback: { allowed: false, reason: "NS 写入开关未开启" },
  allocations: [allocation],
  orders: [
    {
      subPurchaseOrderId: "200",
      orderNo: "SUB-1",
      parentOrderNo: "PO-1",
      parentOrderId: "100",
      amount: "100.50",
      lineCount: 1,
      eligibleBillIds: ["9"],
      allocations: [{ allocationId: "1", purchaseLineId: "10", amount: "100.50" }],
    },
  ],
  candidates: {
    queryId: "q1",
    readCompletedAt: "2026-10-28",
    purchaseOrders: [
      {
        id: "100",
        reason: "已查询",
        bills: [
          {
            billId: "9",
            billNumber: "TEST-BILL",
            purchaseOrderId: "100",
            subPurchaseOrderId: "",
            subsidiaryId: "1",
            purchaseOrderNo: "PO-1",
            subPurchaseOrderNo: "",
            subsidiaryName: "上海毅鑫实业有限公司",
            currency: "CNY",
            totalInvoiceAmount: "1200.00",
            receivedInvoiceAmount: "200.00",
            availableInvoiceAmount: "1000.00",
            issues: ["缺少子采购关联"],
          },
        ],
      },
    ],
  },
  plan: null,
  request: null,
  steps,
  billUsage: [],
  checks: null,
  actions: { ...noActions, refresh: true, confirm: true },
  querying: false,
  audit: [],
  ...changes,
});

test("含票面尾差的任务在开票明细中说明差额和审核说明", () => {
  const plain = render(Content, { task: task(), busy: false, ...handlers });
  assert.doesNotMatch(plain, /按尾差计入/);
  const html = render(Content, {
    task: task({
      state: "needs_preview",
      actions: { ...noActions, confirmPreview: true },
      tail: { amount: "0.52", note: "单价四舍五入" },
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /票面比子采购单多 0\.52 元，已按尾差计入本次开票金额。审核说明：单价四舍五入/);
});

test("调用真实准备接口并原样发送金额、版本和幂等编号", async () => {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(JSON.stringify(task()), { status: 200 });
  };
  try {
    await api.listTasks({
      keyword: "",
      taskNo: "NSWB",
      invoiceNo: "2601",
      supplierName: "供应商",
      parentOrderNo: "PO-100",
      state: "ready",
      group: "pending",
      page: 2,
      pageSize: 20,
    });
    await api.refreshTask("1", 3);
    const body = {
      revision: 3,
      requestId: "request-fixed",
      confirmScope: true,
      evidence: "核实依据",
      orders: [{ subPurchaseOrderId: "200", billId: "9" }],
    };
    await api.confirmPlan("1", body);
    assert.match(calls[0].url, /\/api\/writeback\/tasks\?/);
    assert.match(calls[0].url, /page=2/);
    assert.match(calls[0].url, /group=pending/);
    const sent = new URL(calls[0].url, "http://localhost").searchParams;
    assert.equal(sent.get("supplierName"), "供应商");
    assert.equal(sent.get("parentOrderNo"), "PO-100");
    assert.equal(sent.get("invoiceNo"), "2601");
    assert.equal(sent.get("taskNo"), "NSWB");
    assert.equal(calls[1].url, "/api/writeback/tasks/1/refresh");
    assert.deepEqual(JSON.parse(calls[1].options.body), { revision: 3 });
    assert.deepEqual(JSON.parse(calls[2].options.body), body);
    assert.equal(
      calls.some((call) => /execute|preview|apply/.test(call.url)),
      false,
    );
    await api.confirmPreview("1", 4);
    await api.executeWrite("1", 5);
    const resolve = { revision: 6, outcome: "applied", evidence: "已在 NS 核实", nsRecordId: "7001" };
    await api.resolveWrite("1", resolve);
    assert.equal(calls[3].url, "/api/writeback/tasks/1/preview/confirm");
    assert.deepEqual(JSON.parse(calls[3].options.body), { revision: 4, confirmScope: true });
    assert.equal(calls[4].url, "/api/writeback/tasks/1/execute");
    assert.deepEqual(JSON.parse(calls[4].options.body), { revision: 5 });
    assert.equal(calls[5].url, "/api/writeback/tasks/1/resolve");
    assert.deepEqual(JSON.parse(calls[5].options.body), resolve);
  } finally {
    globalThis.fetch = original;
  }
});

test("保留后端版本冲突错误，不伪装成功", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ error: "候选版本已变化" }), { status: 409 });
  try {
    await assert.rejects(() => api.refreshTask("1", 2), /候选版本已变化/);
  } finally {
    globalThis.fetch = original;
  }
});

test("候选、历史风险与不写入状态明确展示", () => {
  const html = render(Content, { task: task(), busy: false, ...handlers });
  assert.match(html, /历史发票，须人工核实/);
  assert.match(html, /查看匹配审核/);
  // 没有发票比对页面权限的采购人员不显示该入口。
  assert.doesNotMatch(
    render(Content, { task: task(), busy: false, canMatch: false, ...handlers }),
    /查看匹配审核/,
  );
  assert.match(html, /归属需要核实/);
  // 候选账单显示母采购单号、子采购单号与子公司名称，不显示 NS 内部 ID
  assert.match(html, /NS 账单未填子采购单/);
  assert.match(html, /<td[^>]*>PO-1<\/td>/);
  assert.match(html, /TEST-BILL · 上海毅鑫实业有限公司/);
  // 查询结果直接给出账单金额、已开票与剩余开票金额
  for (const value of ["1,200.00", "200.00", "1,000.00 CNY"]) assert.ok(html.includes(value));
  assert.doesNotMatch(html, /母采购 ID|子采购 ID|子公司 ID|子公司 1</);
  assert.match(html, /type="submit"[^>]*>确认账单归属/);
  assert.doesNotMatch(html, /确认执行|模拟成功|执行回写/);
});

test("查询发现同号登记时展示已有记录并隐藏确认与写入入口", () => {
  const current = task();
  const html = render(Content, {
    task: task({
      state: "conflict",
      stateLabel: "NS 已有同号登记",
      reason: "已拦截重复回写",
      actions: { ...noActions, refresh: true },
      candidates: {
        ...current.candidates,
        registrationCheck: {
          invoiceNumber: current.invoiceNo,
          records: [{ id: "7001", number: current.invoiceNo, date: "2026-10-30" }],
        },
      },
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /NS 已有同号发票登记/);
  assert.match(html, /已拦截重复回写/);
  assert.match(html, /7001/);
  assert.match(html, /TEST-INVOICE/);
  assert.match(html, /2026-10-30/);
  assert.doesNotMatch(html, /type="submit"|回写到 NS/);
});

test("失效任务保留历史方案，隐藏确认入口", () => {
  const html = render(Content, {
    task: task({
      state: "stale",
      stateLabel: "审核已失效",
      actions: noActions,
      plan: {
        allocations: [{ allocationId: "1", billId: "9", amount: "100.50" }],
        orders: [{ subPurchaseOrderId: "200", orderNo: "SUB-1", billId: "9", amount: "100.50" }],
        evidence: "原归属凭据",
        confirmedBy: "财务",
        confirmedAt: "2026-10-28",
      },
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /历史冻结方案（当前不可用）/);
  assert.match(html, /原归属凭据/);
  assert.doesNotMatch(html, /type="submit"/);
});

test("归属核实依据选填，处理记录与方案显示飞书人员姓名", () => {
  const form = render(Form, { task: task(), busy: false, onConfirm() {} });
  assert.match(form, /公司与账单归属核实依据（选填）/);
  assert.doesNotMatch(form, /<textarea[^>]*(required|minLength)/i);
  const html = render(Content, {
    task: task({
      plan: {
        allocations: [{ allocationId: "1", billId: "9", amount: "100.50" }],
        orders: [{ subPurchaseOrderId: "200", orderNo: "SUB-1", billId: "9", amount: "100.50" }],
        evidence: "",
        confirmedBy: "user:fs:gebca2c7",
        confirmedByName: "张三",
        confirmedAt: "2026-11-10",
      },
      audit: [
        { action: "queried", actor: "user:fs:gebca2c7", actorName: "张三", detail: {}, at: "2026-11-10" },
        { action: "queued", actor: "system", actorName: "系统", detail: {}, at: "2026-11-10" },
      ],
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /张三 · 2026-11-10/);
  assert.match(html, /查询完成<\/strong> · 张三/);
  assert.match(html, /生成任务<\/strong> · 系统/);
  assert.doesNotMatch(html, /user:fs:gebca2c7/);
});

test("未查询和空结果独立展示", () => {
  for (const [candidates, expected] of [
    [null, /尚未查询账单/],
    [
      { readCompletedAt: "today", purchaseOrders: [{ id: "100", reason: "无账单", bills: [] }] },
      /未取得可用账单/,
    ],
  ]) {
    assert.match(
      render(Content, {
        task: task({ candidates, actions: { ...noActions, refresh: true } }),
        busy: false,
        ...handlers,
      }),
      expected,
    );
  }
});

test("确认表单保留十进制文本，提交中禁用编辑", () => {
  const html = render(Form, { task: task(), busy: true, onConfirm() {} });
  assert.match(html, /fieldset disabled/);
  assert.match(html, /value="100.50"/);
  assert.match(html, /采购子公司/);
  assert.doesNotMatch(html, /新增分配行|移除/);
  assert.match(html, /readOnly/);
});

test("累计与明细不一致时展示预览差额，确认前没有回写按钮", () => {
  const html = render(Content, {
    task: task({
      state: "needs_preview",
      stateLabel: "待确认回写预览",
      request: request(),
      actions: { ...noActions, confirmPreview: true },
      billUsage: [usage({ consistent: false, detailsTotal: "20.00", difference: "10.00" })],
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /写入后变为 130.50/);
  assert.match(html, /母采购单 PO-1/);
  assert.match(html, /累计与明细不一致/);
  assert.match(html, /明细合计 20.00 元，差额 10.00 元/);
  // 未勾选核对前不能确认金额
  assert.match(html, /disabled=""[^>]*>确认金额/);
  assert.doesNotMatch(html, /回写到 NS/);
});

test("后端允许写入时才显示回写按钮；不允许时展示原因", () => {
  const ready = (allowed) =>
    render(Content, {
      task: task({
        state: "ready",
        stateLabel: "待写入 NS",
        writeback: { allowed, reason: allowed ? "可写入 NS" : "该供应商尚未列入回写白名单" },
        request: request({
          needsConfirmation: false,
          preview: [{ ...request().preview[0], consistent: true }],
        }),
        actions: { ...noActions, execute: allowed },
      }),
      busy: false,
      ...handlers,
    });
  assert.match(ready(true), /回写到 NS/);
  assert.doesNotMatch(ready(false), /回写到 NS/);
  assert.match(ready(false), /暂不能写入：该供应商尚未列入回写白名单/);
});

test("提交即显示正在回写，后端执行中即使保留旧允许动作也不能重复点击", () => {
  for (const [state, writing] of [
    ["ready", true],
    ["executing", false],
  ]) {
    const html = render(Content, {
      task: task({
        state,
        request: request({ state: state === "executing" ? "executing" : "pending" }),
        actions: { ...noActions, execute: true },
      }),
      busy: writing,
      writing,
      ...handlers,
    });
    assert.match(html, /disabled="" aria-busy="true"[^>]*>正在回写…/);
    assert.doesNotMatch(html, />回写到 NS</);
    if (writing) assert.match(html, /正在回写 NS/);
  }
});

test("部分完成只能标记已登记；结果不明可标记未写入，均无直接重发", () => {
  const view = (state, markNotWritten) =>
    render(Content, {
      task: task({
        state,
        stateLabel: state === "partial" ? "部分写入，待核实" : "结果不明，待核实",
        request: request({ state, nsRecordId: state === "partial" ? "7001" : null }),
        actions: { ...noActions, resolve: true, markNotWritten },
      }),
      busy: false,
      ...handlers,
    });
  // 部分写入从状态卡打开弹窗核实；结果不明时表单直接展开。
  const partial = view("partial", false);
  assert.match(partial, />已在 NS 手工补齐</);
  assert.match(partial, /发票记录 7001 已在 NS 建成/);
  assert.doesNotMatch(partial, /type="radio"/);
  assert.doesNotMatch(partial, /NS 没有任何写入/);
  const unknown = view("unknown", true);
  assert.match(unknown, /核实 NS 写入结果/);
  assert.match(unknown, /NS 没有任何写入，可重新写入/);
  assert.doesNotMatch(unknown, /重试|回写到 NS/);
});

test("部分写入可补写账单：后端允许时按钮可用，不允许时展示原因，结果不明时不出现", () => {
  const view = (state, repair) =>
    render(Content, {
      task: task({
        state,
        stateLabel: "部分写入，待核实",
        request: request({ state, nsRecordId: state === "partial" ? "7001" : null }),
        actions: { ...noActions, resolve: true, repair: repair.allowed },
        repair,
      }),
      busy: false,
      ...handlers,
    });
  const allowed = view("partial", { allowed: true, reason: "可补写账单" });
  assert.match(allowed, />补写账单</);
  assert.match(allowed, /发票记录 7001 已在 NS 建成/);
  assert.doesNotMatch(allowed, /disabled=""[^>]*>补写账单/);
  // 两种方式并存：点“补写账单”，或在 NS 手工补齐后填写依据标记完成
  assert.match(allowed, />已在 NS 手工补齐</);
  const closed = view("partial", { allowed: false, reason: "NS 写入开关未开启，方案停在待写入" });
  assert.match(closed, /disabled=""[^>]*>补写账单/);
  assert.match(closed, /暂不能补写：NS 写入开关未开启/);
  assert.doesNotMatch(view("unknown", { allowed: false, reason: "" }), />补写账单</);
});

test("补写账单只发送任务版本，不发送金额或账单", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, options });
    return Response.json(task());
  });
  await api.repairBills("12", 7);
  assert.equal(calls[0].url, "/api/writeback/tasks/12/repair");
  assert.equal(calls[0].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[0].options.body), { revision: 7 });
});

test("同一子采购单三条明细只需选择一次目标账单，后端金额原样展示", () => {
  const value = task();
  value.orders[0] = {
    ...value.orders[0],
    amount: "1011.00",
    lineCount: 3,
    allocations: [1, 2, 3].map((id) => ({
      allocationId: String(id),
      purchaseLineId: String(id),
      amount: "337.00",
    })),
  };
  const html = render(Form, { task: value, busy: false, onConfirm() {} });
  assert.equal((html.match(/<select/g) || []).length, 1);
  assert.match(html, /value="1011.00"/);
  assert.doesNotMatch(html, /337.00|新增分配行|移除/);
  assert.match(render(Content, { task: value, busy: false, ...handlers }), /3 条明细/);
});

test("电商详情同时展示马帮原单和 NS 母采购单，拦截状态不提供人工分配", () => {
  const current = task();
  current.businessLine = "ecommerce";
  current.state = "blocked";
  current.reason = "可用账单额度不足，已拦截回写";
  current.actions.confirm = false;
  current.orders[0].mabangId = "1731938969";
  current.orders[0].parentOrderNo = "POE20260828065";
  const html = render(Content, { task: current, busy: false, ...handlers });
  assert.match(html, /马帮 1731938969/);
  assert.match(html, /POE20260828065/);
  assert.match(html, /按马帮原 PO 核对/);
  assert.match(html, /可用账单额度不足/);
  assert.doesNotMatch(html, /type="submit"|NS 账单未填子采购单/);
});

test("电商按原 PO 列出可用账单及三项金额，本次金额按字符串原样提交", async () => {
  const current = task({ businessLine: "ecommerce" });
  const order = current.orders[0];
  order.subPurchaseOrderId = "EC-1:PO-1";
  order.eligibleBillIds = ["9", "10"];
  const list = current.candidates.purchaseOrders[0].bills;
  list.push(
    { ...list[0], billId: "10", billNumber: "另一张账单" },
    { ...list[0], billId: "11", billNumber: "不可选账单" },
  );
  const html = render(Form, { task: current, busy: false, ...handlers });
  assert.match(html, /本次应开票<\/dt><dd>100.50/);
  for (const header of ["账单金额", "已开票金额", "剩余开票金额", "本次开票金额"])
    assert.match(html, new RegExp(`${header}（元）`));
  assert.match(html, /TEST-BILL 本次开票金额/);
  assert.match(html, /另一张账单 本次开票金额/);
  assert.doesNotMatch(html, /不可选账单/);
  assert.match(html, /disabled=""[^>]*>下一步：核对金额/);
  const original = globalThis.fetch;
  const submitted = [];
  globalThis.fetch = async (url, options) => {
    submitted.push([url, JSON.parse(options.body)]);
    return new Response(JSON.stringify(current), { status: 200 });
  };
  try {
    const body = {
      requestId: "0f8fad5b-d9cb-469f-a165-70867728950e",
      revision: 3,
      evidence: "",
      confirmScope: true,
      billSplits: [
        { orderKey: "EC-1:PO-1", billId: "9", amount: "40.50" },
        { orderKey: "EC-1:PO-1", billId: "10", amount: "60" },
      ],
    };
    await api.confirmPlan("1", body);
    assert.deepEqual(submitted, [["/api/writeback/tasks/1/confirm", body]]);
  } finally {
    globalThis.fetch = original;
  }
});

test("电商混合分配按原 PO 展示后端核算结果，唯一账单只读且排在后面", async (t) => {
  const current = task({ businessLine: "ecommerce" });
  const first = current.orders[0];
  first.eligibleBillIds = ["9", "10"];
  current.orders.push({
    ...first,
    subPurchaseOrderId: "201",
    parentOrderNo: "PO-2",
    amount: "110044.00",
    eligibleBillIds: ["11"],
  });
  const [bill] = current.candidates.purchaseOrders[0].bills;
  current.candidates.purchaseOrders[0].bills.push({ ...bill, billId: "10", billNumber: "手动二" });
  current.candidates.purchaseOrders.push({
    id: "101",
    bills: [
      { ...bill, billId: "11", billNumber: "唯一账单", purchaseOrderId: "101", purchaseOrderNo: "PO-2" },
    ],
  });
  current.allocationProgress = {
    allowed: false,
    reason: "金额不足",
    groups: [
      { orderKey: "200", automaticBillId: null, assigned: "50.00", remaining: "50.50", status: "待分配" },
      {
        orderKey: "201",
        automaticBillId: "11",
        assigned: "110044.00",
        remaining: "0.00",
        status: "自动匹配",
      },
    ],
  };
  const html = render(Form, { task: current, busy: false, ...handlers });
  assert.match(html, /已分配<\/dt><dd>50.00/);
  assert.match(html, /待分配<\/dt><dd>50.50/);
  assert.match(html, /自动匹配/);
  assert.match(html, /唯一账单/);
  assert.match(html, /110,044.00/);
  assert.doesNotMatch(html, /唯一账单 本次开票金额/);
  assert.ok(html.indexOf("母采购单 PO-1") < html.indexOf("母采购单 PO-2"));
  const lines = [{ orderKey: "200", billId: "9", amount: "50.00" }];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "/api/writeback/tasks/1/allocation-progress");
    assert.deepEqual(JSON.parse(options.body), { revision: 3, billSplits: lines });
    return Response.json(current.allocationProgress);
  });
  assert.deepEqual(await api.allocationProgress("1", 3, lines), current.allocationProgress);
});

test("单张账单直接显示账单金额、已开票与剩余开票金额，写入后更新", () => {
  const view = (changes, bill) =>
    render(Content, {
      task: task({
        actions: noActions,
        request: request({ needsConfirmation: false }),
        ...changes,
        billUsage: [bill],
      }),
      busy: false,
      ...handlers,
    });
  const ready = view({ state: "ready", writeback: { allowed: true, reason: "可写入 NS" } }, usage());
  assert.match(ready, /等你确认，尚未写入 NS/);
  assert.match(ready, /账单金额<\/dt><dd>1,000.00/);
  assert.match(ready, /已开票金额<\/dt><dd>30.00/);
  assert.match(ready, /剩余开票金额<\/dt><dd>970.00/);
  assert.match(ready, /写入后变为 869.50/);
  const written = usage({ result: "updated", resultLabel: "已更新" });
  const done = view(
    { state: "applied", reason: "NS 已登记，发票记录 ID 7001" },
    { ...written, current: written.after },
  );
  assert.match(done, /已开票金额<\/dt><dd>130.50/);
  assert.match(done, /剩余开票金额<\/dt><dd>869.50/);
  assert.match(done, /本次增加 100.50/);
  // 结果不明时不推断 NS 现值，只给出应有金额。
  const unknown = view(
    { state: "unknown" },
    usage({ result: "unknown", resultLabel: "待核实", current: { billed: "", remaining: "" } }),
  );
  assert.match(unknown, /已开票金额<\/dt><dd>待核实/);
  assert.match(unknown, /应为 130.50/);
});

test("多张账单逐行标明写入结果，核对清单与进度按后端结论展示", () => {
  const html = render(Content, {
    task: task({
      state: "partial",
      actions: { ...noActions, resolve: true, repair: true },
      request: request({ state: "partial", nsRecordId: "7001", needsConfirmation: false }),
      steps: steps.map((step) =>
        step.key === "write" ? { ...step, state: "attention", description: "只写入了一部分" } : step,
      ),
      billUsage: [
        usage({ result: "updated", resultLabel: "已更新" }),
        usage({ billId: "10", billNumber: "第二张", result: "not_updated", resultLabel: "未更新" }),
      ],
      checks: {
        passed: false,
        summary: "1 项须核对",
        items: [
          { key: "capacity", label: "账单剩余开票金额足够", passed: true, reason: "" },
          { key: "registration", label: "NS 没有同号发票", passed: false, reason: "尚未完成核对" },
        ],
      },
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /2 张账单的开票情况/);
  assert.match(html, /已更新/);
  assert.match(html, /未更新/);
  assert.match(html, /1 项须核对/);
  assert.match(html, /尚未完成核对/);
  assert.match(html, /data-state="attention" aria-current="step"/);
  assert.match(html, /需要处理/);
});

test("后端 UTC 时间按北京时间显示", () => {
  const html = render(Content, {
    task: task({
      actions: noActions,
      audit: [
        {
          action: "write_finished",
          actor: "system",
          actorName: "系统",
          detail: {},
          at: "2026-12-25T04:01:35.980746Z",
        },
      ],
    }),
    busy: false,
    ...handlers,
  });
  assert.match(html, /2026-12-25 12:01/);
  assert.doesNotMatch(html, /T04:01/);
});
