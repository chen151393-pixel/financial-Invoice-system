import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, Jobs, Dialog, Api, SearchForm, ReceiptRow, QueryState;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  ({ CustomsImportJobs: Jobs } = await server.ssrLoadModule(
    "/src/modules/review/components/CustomsImportJobs.tsx",
  ));
  ({ CustomsImportDialog: Dialog } = await server.ssrLoadModule(
    "/src/modules/review/components/CustomsImportDialog.tsx",
  ));
  Api = await server.ssrLoadModule("/src/modules/review/customs-api.ts");
  QueryState = await server.ssrLoadModule("/src/modules/review/customs-query-state.ts");
  ({ CustomsSearchForm: SearchForm } = await server.ssrLoadModule(
    "/src/modules/review/components/CustomsSearchForm.tsx",
  ));
  ({ CustomsReceiptRow: ReceiptRow } = await server.ssrLoadModule(
    "/src/modules/review/components/CustomsReceiptRow.tsx",
  ));
});
after(() => server?.close());

test("合同号与抬头、报关号、品名、日期组合查询在 URL 重建后保持", () => {
  const criteria = {
    titleId: "100",
    contractNo: "000A",
    declarationNo: "REAL",
    name: "相纸",
    consignee: "ACME",
    exportFrom: "2026-12-01",
    exportTo: "2026-12-09",
    difference: "unit_mismatch",
  };
  const params = QueryState.customsSearchParams(
    new URLSearchParams("exactDeclarationNo=REAL001"),
    criteria,
    "different",
  );
  const restored = QueryState.customsQueryFromParams(params);
  for (const [key, value] of Object.entries(criteria)) assert.equal(restored[key], value);
  assert.equal(restored.status, "different");
  assert.equal(restored.exactDeclarationNo, "");
  const cleared = QueryState.customsSearchParams(
    params,
    {
      ...criteria,
      titleId: "",
      contractNo: "",
      declarationNo: "",
      name: "",
      consignee: "",
      exportFrom: "",
      exportTo: "",
      difference: "",
    },
    "all",
  );
  assert.equal(cleared.toString(), "");
});

test("海关查询保持抬头筛选并显示出口合同号，不提供外贸/电商切换", () => {
  const html = renderToStaticMarkup(
    createElement(SearchForm, {
      busy: false,
      counts: null,
      onSearch() {},
      initial: {
        titleId: "100",
        contractNo: "000A",
        declarationNo: "",
        name: "",
        consignee: "",
        exportFrom: "",
        exportTo: "",
        difference: "",
      },
    }),
  );
  assert.match(html, /抬头/);
  assert.match(html, /出口合同号/);
  assert.doesNotMatch(html, /合同协议号/);
  assert.match(html, /name="contractNo"[^>]*value="000A"/);
  assert.doesNotMatch(html, /外贸工作区|电商工作区|业务线切换/);
});

test("海关主行展示抬头与合同号，物流未接审核不显示外贸双审进度", () => {
  const receipt = {
    id: 1,
    sourceSystem: "logistics",
    sourceLabel: "物流系统",
    businessLine: "ecommerce",
    titleName: "同一抬头",
    declarationNo: "LOG001",
    contractNo: "000A-01",
    exportDate: "",
    taxType: "",
    customsDoc: "",
    usageFlag: "",
    nsLineCount: null,
    itemCount: 1,
    nsRecordNo: "",
    consignee: { state: "empty", value: "", label: "未提供", note: "" },
    status: "ns_missing",
    statusLabel: "物流来源已识别，待接入比对",
    statusNote: "",
    totalComparison: "not_compared",
    approvalProgress: null,
    groups: [],
    approval: {
      approved: false,
      allowed: false,
      autoAllowed: false,
      label: "待核实",
      reason: "电商审核尚未接入",
    },
  };
  const html = renderToStaticMarkup(
    createElement(
      "table",
      null,
      createElement(ReceiptRow, {
        receipt,
        open: false,
        busy: false,
        batch: false,
        selected: false,
        onToggle() {},
        onSelect() {},
        onApprove() {},
      }),
    ),
  );
  assert.match(html, /同一抬头/);
  assert.match(html, /000A-01/);
  assert.match(html, /待接入比对/);
  assert.doesNotMatch(html, /等待财务审核|已生成任务/);
});

test("电商双审后缺任务时显示恢复入口，办理中禁用操作", () => {
  const receipt = {
    id: 51,
    sourceSystem: "logistics",
    businessLine: "ecommerce",
    declarationNo: "223120260005227144",
    exportDate: "",
    taxType: "",
    nsLineCount: 1,
    itemCount: 1,
    nsRecordNo: "1836",
    consignee: { state: "empty", value: "", label: "未提供" },
    status: "matched",
    statusLabel: "一致",
    totalComparison: "matched",
    groups: [],
    approval: {
      approved: true,
      allowed: true,
      autoAllowed: false,
      label: "人工审核通过",
      reason: "恢复任务",
    },
    approvalProgress: {
      finance: { status: "approved", label: "财务已通过", reason: "" },
      customs: { status: "approved", label: "人工审核通过", reason: "" },
      status: "no_task",
      label: "待恢复开票任务",
      nextStep: "customs",
      taskIds: [],
      reason: "任务缺失",
    },
  };
  const render = (busy, row = receipt) =>
    renderToStaticMarkup(
      createElement(
        "table",
        null,
        createElement(ReceiptRow, {
          receipt: row,
          busy,
          open: false,
          batch: false,
          selected: false,
          onToggle() {},
          onSelect() {},
          onApprove() {},
        }),
      ),
    );
  const html = render(false);
  assert.match(html, /人工审核通过/);
  assert.match(html, /财务已通过/);
  assert.match(html, /恢复开票任务/);
  assert.doesNotMatch(html, /等待财务审核/);
  assert.match(render(true), /disabled=""[^>]*>恢复开票任务/);
  const exempt = render(false, {
    ...receipt,
    approval: { ...receipt.approval, allowed: false },
    approvalProgress: {
      ...receipt.approvalProgress,
      status: "not_required",
      label: "无需开票",
      nextStep: "details",
      reason: "该电商采购抬头无需开票",
    },
  });
  assert.match(exempt, /无需开票/);
  assert.doesNotMatch(exempt, /恢复开票任务|查看任务/);
});

const job = (status, extra = {}) => ({
  id: "1",
  fileName: "11月海关回执.xlsx",
  status,
  statusLabel: {
    pending: "等待后台处理",
    running: "正在解析与比对",
    completed: "导入成功",
    failed: "导入失败",
  }[status],
  error: "",
  result: null,
  ...extra,
});
const render = (value, error = "", showCompleted = false) =>
  renderToStaticMarkup(createElement(Jobs, { jobs: [value], error, showCompleted }));

test("接收与处理中只显示等待后台完成，不冒充成功", () => {
  for (const status of ["pending", "running"]) {
    const html = render(job(status));
    assert.match(html, /尚未导入完成/);
    assert.match(html, /可关闭弹窗/);
    assert.doesNotMatch(html, /导入成功|已保存|data-tone="success"/);
  }
});

test("后台失败显式说明未导入、原有数据未替换并保留原因", () => {
  const html = render(job("failed", { error: "第3行成交数量不是有效数值" }));
  assert.match(html, /role="alert"/);
  assert.match(html, /第3行成交数量不是有效数值/);
  assert.match(html, /本文件未导入/);
  assert.match(html, /原有数据未被此文件替换/);
  assert.doesNotMatch(html, /导入成功|已保存/);
});

test("页面不常驻成功提示，导入弹窗仍展示保存数量与逐张结果", () => {
  const completed = job("completed", {
    result: {
      fileName: "11月海关回执.xlsx",
      rows: 24,
      created: 15,
      replaced: 0,
      unchanged: 0,
      columns: ["出口报关单号"],
      ignoredColumns: [],
      declarations: Array.from({ length: 15 }, (_, index) => ({
        declarationNo: `REAL${index}`,
        itemCount: index ? 1 : 10,
        resultLabel: "新增",
        status: "ns_missing",
        statusLabel: "未找到 NS 报关单",
        consignee: { state: "pending", label: "待关联" },
      })),
    },
  });
  assert.equal(render(completed), "");
  const html = render(completed, "", true);
  assert.match(html, /导入成功/);
  assert.match(html, /已保存 15 张报关单、24 项明细/);
  assert.match(html, /REAL14/);
});

test("进度查询中断显示待核实，上传弹窗不再显示4MB或关闭并查看结果", () => {
  assert.match(render(job("pending"), "网络连接中断"), /暂时无法确认导入进度/);
  const html = renderToStaticMarkup(
    createElement(Dialog, {
      jobs: [],
      progressError: "",
      onClose() {},
      onQueued() {},
    }),
  );
  assert.match(html, /上传并后台导入/);
  assert.match(html, /按出口报关单号识别来源/);
  assert.match(html, /出口合同号读取文件中的同名列，兼容旧版列名/);
  assert.match(html, /本批次抬头（必选）/);
  assert.match(html, /role="combobox"/);
  assert.doesNotMatch(html, /4MB|关闭并查看结果|导入并匹配/);
});

test("抬头搜索交给后端并携带取消信号，列表筛选传递账套编号", async () => {
  const previous = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(JSON.stringify({ items: [] }), { status: 200 });
  };
  try {
    const controller = new AbortController();
    await Api.queryCustomsTitles("上海毅鑫", controller.signal);
    assert.equal(
      calls[0].url,
      `/api/review/customs-receipts/titles?search=${encodeURIComponent("上海毅鑫")}`,
    );
    assert.equal(calls[0].options.signal, controller.signal);
    await Api.queryCustomsReceipts({ titleId: "100", exportFrom: "", exportTo: "", page: 2 });
    const body = JSON.parse(calls[1].options.body);
    assert.equal(body.titleId, "100");
    assert.equal(body.page, 2);
  } finally {
    globalThis.fetch = previous;
  }
});

test("同批文件上传包含所选抬头编号，名称由后端核实", async () => {
  const previousFetch = globalThis.fetch;
  const previousReader = globalThis.FileReader;
  let sent;
  globalThis.FileReader = class {
    readAsDataURL() {
      this.result = "data:application/octet-stream;base64,dGVzdA==";
      this.onload();
    }
  };
  globalThis.fetch = async (url, options) => {
    sent = JSON.parse(options.body);
    return new Response(JSON.stringify({ status: "pending" }), { status: 202 });
  };
  try {
    await Api.importCustomsReceipt({ name: "回执.xlsx" }, "100");
    assert.deepEqual(sent, { filename: "回执.xlsx", content: "dGVzdA==", titleId: "100" });
  } finally {
    globalThis.fetch = previousFetch;
    if (previousReader) globalThis.FileReader = previousReader;
    else delete globalThis.FileReader;
  }
});
