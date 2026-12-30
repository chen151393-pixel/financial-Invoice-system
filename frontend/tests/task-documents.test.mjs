import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

// 合成样本只用于组件验证，不连接真实 NS、共享盘或业务数据库。
let server,
  api,
  uploadApi,
  invoiceApi,
  Declarations,
  Signed,
  Upload,
  Results,
  Dropzone,
  TaskDocuments,
  TaskReview,
  OrderReceipts,
  InvoiceFileUploadAction,
  CompletionMissing,
  ContractSheet,
  InvoiceFileCompletion;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  api = await server.ssrLoadModule("/src/modules/task/api/task.ts");
  ({ DeclarationDocuments: Declarations } = await server.ssrLoadModule(
    "/src/modules/task/components/DeclarationDocuments.tsx",
  ));
  ({ SignedContracts: Signed } = await server.ssrLoadModule(
    "/src/modules/task/components/SignedContracts.tsx",
  ));
  uploadApi = await server.ssrLoadModule("/src/modules/task/api/signed-upload.ts");
  invoiceApi = await server.ssrLoadModule("/src/modules/matching/api/invoice-file-api.ts");
  ({ SignedContractUpload: Upload } = await server.ssrLoadModule(
    "/src/modules/task/components/SignedContractUpload.tsx",
  ));
  ({ SignedUploadResults: Results } = await server.ssrLoadModule(
    "/src/modules/task/components/SignedUploadResults.tsx",
  ));
  ({ FileDropzone: Dropzone } = await server.ssrLoadModule("/src/shared/components/ui/FileDropzone.tsx"));
  ({ TaskDocuments } = await server.ssrLoadModule("/src/modules/task/components/TaskDocuments.tsx"));
  ({ TaskReview } = await server.ssrLoadModule("/src/modules/task/components/TaskReview.tsx"));
  ({ OrderReceipts } = await server.ssrLoadModule("/src/modules/task/components/OrderReceipts.tsx"));
  ({ default: InvoiceFileUploadAction } = await server.ssrLoadModule("/src/app/InvoiceFileUploadAction.tsx"));
  ({ CompletionMissing } = await server.ssrLoadModule("/src/modules/task/components/CompletionMissing.tsx"));
  ({ ContractSheet } = await server.ssrLoadModule("/src/modules/task/components/ContractSheet.tsx"));
  ({ InvoiceFileCompletion } = await server.ssrLoadModule(
    "/src/modules/task/components/InvoiceFileCompletion.tsx",
  ));
});
after(async () => {
  await server?.close();
});

const allowed = { allowed: true, reason: "从 NS 下载并保存到共享盘" };

const receiptTask = {
  id: "9",
  currency: "CNY",
  expectedAmount: "330588",
  receivedAmount: "20.125",
  outstandingAmount: "330580",
};
const receipts = (detail, uploadAction, onNotification = () => {}) =>
  renderToStaticMarkup(
    createElement(OrderReceipts, {
      detail: { task: receiptTask, compare: { allowed: true, reason: "在发票比对页审核" }, ...detail },
      uploadAction,
      onNotification,
    }),
  );

test("发票比对按子采购单合并展示收票金额、结论、对应发票和原文件", () => {
  const row = {
    invoiceId: "1",
    invoiceNumber: "26000000000000000001",
    recordNumber: "CD870",
    orderNumbers: ["SUB-200", "SUB-201"],
    invoiceDate: "2026-12-05",
    amount: "12000.5",
    currency: "CNY",
    uploaded: true,
    filename: "发票_26000000000000000001.pdf",
    archivePath: "/mnt/contracts/进项发票.pdf",
    uploadedAt: "2026-12-07T01:00:00Z",
    uploadedBy: "张采购",
    taskId: "9",
    fileId: "31",
  };
  const missing = {
    ...row,
    invoiceId: "2",
    invoiceNumber: "26000000000000000002",
    orderNumbers: ["SUB-200"],
    amount: null,
    uploaded: false,
    taskId: null,
    fileId: null,
    filename: "",
    archivePath: null,
    uploadedAt: null,
    uploadedBy: "",
  };
  const order = {
    orderId: "200",
    orderNumber: "SUB-200",
    recordNumber: "CD870",
    taskId: "9",
    expectedAmount: "12000.5",
    receivedAmount: "12000.5",
    outstandingAmount: "0",
    currency: "CNY",
    receiptStatus: "received",
    receiptStatusLabel: "已收齐",
    invoices: [row, missing],
  };
  const invoiceFiles = {
    items: [row, missing],
    orders: [
      order,
      {
        ...order,
        orderId: "201",
        orderNumber: "SUB-201",
        taskId: "10",
        expectedAmount: null,
        receivedAmount: "0",
        outstandingAmount: null,
        receiptStatus: "open",
        receiptStatusLabel: "未收票",
        invoices: [],
      },
    ],
    summary: "1 / 2 已归档",
    pendingCount: 1,
    upload: { allowed: true, reason: "可上传" },
  };
  const memberTasks = [
    { id: "9", statusLabel: "资料待补齐" },
    { id: "10", statusLabel: "等待供应商开票" },
  ];
  const html = receipts(
    { invoiceFiles, grouped: true, memberTasks },
    createElement("button", null, "上传发票文件"),
  );
  for (const value of [
    "发票文件 1 / 2 已归档",
    "尚缺 1 份发票文件",
    "上传发票文件",
    "查看通知与催票",
    "张采购",
    "2026-12-05 开票",
    "一票对应 2 张子采购单",
    "/mnt/contracts/进项发票.pdf",
  ])
    assert.ok(html.includes(value), value);
  // 每单的金额、结论与发票在同一块内，不再需要展开或跨卡片对照
  const [first, second] = html.split('<li class="it-order">').slice(1);
  assert.match(
    first,
    /SUB-200[\s\S]*CD870 · 资料待补齐[\s\S]*12,000\.50 CNY[\s\S]*已收齐[\s\S]*已归档[\s\S]*缺文件/,
  );
  assert.match(
    second,
    /SUB-201[\s\S]*等待供应商开票[\s\S]*金额待确认[\s\S]*未收票[\s\S]*还没有比对通过的发票/,
  );
  // 只有已归档的发票可以预览
  assert.equal((html.match(/aria-label="预览发票/g) || []).length, 1);
  assert.match(html, /aria-label="预览发票 26000000000000000001"/);
  // 合计直接使用后端任务金额，不在浏览器用应开减已收重新计算
  assert.match(html, /合计[\s\S]*330,588\.00 CNY[\s\S]*20\.125 CNY[\s\S]*330,580\.00 CNY/);
  // 单张子采购单不重复列合计
  const single = receipts({ invoiceFiles: { ...invoiceFiles, orders: [order] } });
  assert.doesNotMatch(single, /合计<\/strong>|资料待补齐/);
});

test("未关联发票、接口未提供数据和依据失效分别说明，不用零填补未知金额", () => {
  const empty = receipts(
    {
      invoiceFiles: {
        items: [],
        orders: [{ orderId: "200", orderNumber: "SUB-200", recordNumber: "", invoices: [] }],
        pendingCount: 0,
        summary: "暂无已通过比对的进项发票",
        upload: { allowed: false, reason: "请先完成发票比对" },
      },
    },
    createElement("button", { disabled: true }, "上传发票文件"),
  );
  assert.match(empty, /暂无已通过比对的进项发票/);
  assert.match(empty, /请先完成发票比对/);
  assert.match(empty, /报关单 待补充[\s\S]*金额待确认[\s\S]*收票状态待获取[\s\S]*还没有比对通过的发票/);
  assert.match(empty, /disabled=""[^>]*>上传发票文件/);
  assert.doesNotMatch(empty, /0\.00/);
  const unavailable = receipts({ compare: { allowed: false, reason: "任务依据已变化" } });
  assert.match(unavailable, /任务依据已变化/);
  assert.match(unavailable, /归档状态待获取/);
  assert.match(unavailable, /请刷新任务详情后重试/);
  assert.doesNotMatch(unavailable, /0 \/ 0|已归档/);
});
test("完结资料独立显示进项发票归档事实，区分待比对、待上传、已齐和未知状态", () => {
  for (const [archiveStatus, archiveStatusLabel, summary] of [
    ["unmatched", "待比对关联", "暂无已通过比对的进项发票"],
    ["missing", "待上传", "1 / 2 已归档"],
    ["ready", "已关联发票文件已齐", "2 / 2 已归档"],
  ]) {
    const html = renderToStaticMarkup(
      createElement(InvoiceFileCompletion, {
        data: { archiveStatus, archiveStatusLabel, summary },
        onView() {},
      }),
    );
    assert.ok(html.includes(archiveStatusLabel));
    assert.ok(html.includes(summary));
    assert.match(html, /进项发票文件完结状态/);
    assert.match(html, /<button[^>]*>查看进项发票文件<\/button>/);
    assert.doesNotMatch(html, /上传进项发票文件/);
    assert.match(html, archiveStatus === "ready" ? /data-tone="success"/ : /data-tone="warning"/);
    assert.doesNotMatch(html, /报关发票|上传回签合同|资料已全部到齐/);
  }
  const unknown = renderToStaticMarkup(createElement(InvoiceFileCompletion, { onView() {} }));
  assert.match(unknown, /归档状态待获取/);
  assert.doesNotMatch(unknown, /0 \/ 0|已关联发票文件已齐/);
});

test("完结资料把待补传的进项发票文件与影响完结的缺件一并列出", () => {
  const render = (completion) =>
    renderToStaticMarkup(createElement(CompletionMissing, { completion, ready: "回签合同已齐" }));
  const both = render({ missing: ["回签合同"], reminders: ["进项发票文件"] });
  assert.match(both, /尚缺：回签合同.*尚缺：进项发票文件/);
  assert.doesNotMatch(both, /已齐/);
  const reminder = render({ missing: [], reminders: ["进项发票文件"] });
  assert.match(reminder, /回签合同已齐.*尚缺：进项发票文件/);
  // 旧版接口不返回 reminders
  assert.doesNotMatch(render({ missing: [] }), /尚缺/);
  assert.match(render(null), /资料情况待获取/);
});

test("合同预览把后端返回的印章放在指定单元格，无章合同不显示图片", () => {
  const cell = (text) => ({ text, rowSpan: 1, colSpan: 1 });
  const rows = [[cell("合同")], [cell("需方："), cell("测试需方")]];
  const stamp = {
    image: "data:image/png;base64,AA==",
    row: 1,
    cell: 1,
    left: 2,
    top: 3,
    width: 228,
    height: 178,
  };
  const html = renderToStaticMarkup(createElement(ContractSheet, { rows, stamp }));
  assert.match(
    html,
    /测试需方<img src="data:image\/png;base64,AA==" alt="需方印章" width="228" height="178"/,
  );
  assert.equal(html.match(/<img/g).length, 1);
  assert.doesNotMatch(renderToStaticMarkup(createElement(ContractSheet, { rows })), /<img/);
});

test("右侧完结资料并列显示查看与上传入口，受限时保留归档进度与原因", () => {
  function render(summary, upload) {
    return renderToStaticMarkup(
      createElement(InvoiceFileCompletion, {
        data: { summary, upload },
        onView() {},
        uploadAction: createElement(InvoiceFileUploadAction, {
          label: "上传进项发票文件",
          disabled: !upload.allowed,
          onUploaded() {},
        }),
      }),
    );
  }
  const pending = render("暂无已通过比对的进项发票", {
    allowed: false,
    reason: "暂无已通过比对的进项发票，请先完成发票比对",
  });
  assert.match(pending, /disabled=""[^>]*>上传进项发票文件/);
  assert.match(pending, /请先完成发票比对/);
  assert.equal(pending.match(/暂无已通过比对的进项发票/g).length, 1);
  const blocked = render("1 / 2 已归档", { allowed: false, reason: "共享盘未配置" });
  assert.match(blocked, /1 \/ 2 已归档 · 共享盘未配置/);
  assert.match(blocked, /disabled=""[^>]*>上传进项发票文件/);
  for (const summary of ["0 / 1 已归档", "1 / 2 已归档"]) {
    const html = render(summary, { allowed: true, reason: "可上传" });
    assert.match(html, /查看进项发票文件<\/button><button[^>]*>上传进项发票文件<\/button>/);
    assert.doesNotMatch(html, /disabled|role="dialog"/);
  }
});

const documents = [
  {
    type: "customs_declaration",
    label: "报关单",
    status: "archived",
    statusLabel: "已保存到共享盘",
    files: [{ filename: "报关单_CD870.pdf", path: "\\\\share\\2026年09月\\CD870_REAL870\\报关单_CD870.pdf" }],
    error: "",
    attempts: 1,
    archivedAt: "2026-10-23T01:00:00Z",
    retry: { allowed: true, reason: "重新从 NS 下载；内容不同时不覆盖已归档文件" },
  },
  {
    type: "sales_contract",
    label: "销售合同",
    status: "failed",
    statusLabel: "下载失败",
    files: [],
    error: "NS 中暂无该报关单的销售合同文件，请在 NS 补齐后重试",
    attempts: 2,
    archivedAt: null,
    retry: allowed,
  },
  {
    type: "invoice",
    label: "发票",
    status: "pending",
    statusLabel: "待下载",
    files: [],
    error: "",
    attempts: 0,
    archivedAt: null,
    retry: { allowed: false, reason: "报关资料下载接口尚未配置" },
  },
];

function declarationGroups(docs) {
  const row = (type) => {
    const doc = docs.find((item) => item.type === type);
    return doc ? { ...doc, taskId: "7", recordNumber: "CD870" } : null;
  };
  return [
    {
      taskId: "7",
      recordNumber: "CD870",
      declarationNumber: "REAL870",
      customs: row("customs_declaration"),
      sales: row("sales_contract"),
      invoice: row("invoice"),
    },
  ];
}

test("报关资料按报关单展示状态，销售合同仅显示状态并继续隐藏下载入口", () => {
  const html = renderToStaticMarkup(
    createElement(Declarations, { groups: declarationGroups(documents), count: 1, busy: null, onRetry() {} }),
  );
  assert.match(html, /CD870_REAL870/);
  assert.match(html, /销售合同/);
  assert.doesNotMatch(html, /下载销售合同|已尝试 2 次|NS 中暂无/);
  assert.match(html, /aria-label="CD870 重新下载报关单"/);
  // 接口未配置：按钮禁用并写明原因，不冒充可下载
  assert.match(html, /<button[^>]*disabled=""[^>]*aria-label="CD870 下载发票"/);
  assert.match(html, /报关资料下载接口尚未配置/);
  assert.match(html, /下载失败不影响通知供应商/);
});

test("销售合同仅展示状态不影响其他资料的失败原因和重试按钮", () => {
  const html = renderToStaticMarkup(
    createElement(Declarations, {
      groups: declarationGroups([
        documents[1],
        {
          ...documents[2],
          status: "failed",
          statusLabel: "下载失败",
          attempts: 3,
          error: "发票下载失败，请稍后重试",
          retry: allowed,
        },
      ]),
      busy: null,
      onRetry() {},
    }),
  );
  assert.doesNotMatch(html, /下载销售合同|NS 中暂无/);
  assert.match(html, /失败原因：发票下载失败，请稍后重试/);
  assert.match(html, /已尝试 3 次/);
  assert.match(html, /aria-label="CD870 下载发票"[^>]*>重试下载/);
});

test("回签合同按子采购单显示是否已上传，并提供上传入口", () => {
  const contracts = [
    {
      taskId: "4",
      contractId: "8",
      revoke: { allowed: true, reason: "允许撤销" },
      orderId: "1",
      orderNumber: "SUB-200",
      uploaded: true,
      filename: "回签合同_SUB-200.pdf",
      archivePath: "\\\\share\\CD870_REAL870\\回签合同_SUB-200.pdf",
      uploadedAt: "2026-10-23T02:00:00Z",
      uploadedBy: "user:admin",
    },
    {
      orderId: "2",
      orderNumber: "SUB-201",
      uploaded: false,
      filename: "",
      archivePath: null,
      uploadedAt: null,
      uploadedBy: "",
    },
  ];
  const html = renderToStaticMarkup(createElement(Signed, { contracts, disabled: false, onUpload() {} }));
  assert.match(html, /SUB-200[\s\S]*已上传[\s\S]*user:admin/);
  assert.match(html, /SUB-201[\s\S]*尚未上传/);
  assert.match(html, /aria-label="撤销上传 SUB-200"/);
  assert.doesNotMatch(html, /撤销上传 SUB-201/);
  const closed = { ...contracts[0], revoke: { allowed: false, reason: "任务已完结，不能撤销上传" } };
  const locked = renderToStaticMarkup(createElement(Signed, { contracts: [closed], disabled: false }));
  assert.match(locked, /任务已完结，不能撤销上传/);
  assert.match(locked, /aria-label="撤销上传 SUB-200"[^>]*disabled/);
  assert.match(html, /上传回签合同/);
  assert.match(html, /<details class="it-materials it-materials__attachments"><summary>/);
});

test("合并任务按原任务和子采购单撤销，只提交回签版本与幂等请求号", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "/api/tasks/42/signed-contracts/2426/revoke");
    assert.equal(options.method, "POST");
    assert.deepEqual(JSON.parse(options.body), { requestId: "request", contractId: "8" });
    return Response.json({ error: "回签合同已换版" }, { status: 409 });
  });
  await assert.rejects(
    uploadApi.revokeSignedContract({ taskId: "42", orderId: "2426", contractId: "8" }, "request"),
    /回签合同已换版/,
  );
});

test("资料准备集中展示子采购合同、报关资料与回签合同，保留各项操作", () => {
  const prep = {
    contractSummary: "1 / 2 已归档",
    contractsReady: false,
    declarationCount: 1,
    signedSummary: "2 份待补齐",
    signedPendingCount: 2,
    note: "请先归档全部合同",
  };
  const docs = [
    {
      orderId: "200",
      orderNumber: "SUB-200",
      taskId: "7",
      recordNumber: "CD870",
      declarationNumber: "REAL870",
      status: "failed",
      filename: "",
      error: "共享盘不可写",
      prepare: { allowed: false, reason: "请核对共享盘权限" },
    },
  ];
  const detail = {
    task: { businessLine: "trade" },
    preparation: prep,
    documents: docs,
    declarationRows: declarationGroups(documents),
    signedContracts: [],
    reasons: [],
    sourceStatus: "current",
    sourceMessage: "来源已变化，须重新审核",
    compare: { allowed: false },
    reviewRows: [
      {
        taskId: "7",
        recordNumber: "CD870",
        declarationNumber: "REAL870",
        reviewRevision: 3,
        customsStatusLabel: "已通过",
        financeStatusLabel: "已通过",
        orderCount: 2,
      },
    ],
  };
  const html = renderToStaticMarkup(
    createElement(TaskDocuments, {
      detail,
      busy: null,
      onPrepare() {},
      onRetryDeclaration() {},
      onUploadSigned() {},
    }),
  );
  for (const value of ["1 / 2 已归档", "CD870", "共享盘不可写", "请核对共享盘权限"])
    assert.ok(html.includes(value), value);
  for (const value of [
    "报关资料清单",
    "报关单文件",
    "报关发票（NS 下载）",
    "共 1 组",
    'aria-label="CD870 重新下载报关单"',
    'aria-label="CD870 下载发票"',
  ])
    assert.ok(html.includes(value), value);
  assert.match(html, /回签合同/);
  assert.doesNotMatch(html, /进项发票文件清单|上传发票文件/);
  assert.match(html, /在“完结资料”或“发票比对”节点上传进项发票文件/);
  assert.match(html, /2 份待补齐/);
  assert.match(html, /<details class="it-materials it-materials__attachments"><summary>/);
  assert.match(html, /<button[^>]*>上传回签合同<\/button>/);
  assert.ok(html.indexOf("报关资料清单") < html.indexOf("it-materials__attachments"));
  assert.match(html, /<table/);
  assert.match(html, /disabled=""[^>]*>重试保存/);
  assert.match(html, /保存路径|暂无保存路径/);
  const contractTable = html.slice(html.indexOf("<table"), html.indexOf("</table>") + 8);
  assert.doesNotMatch(contractTable, /子采购单 \/ 合同文件|归档详情|归档时间|来源环境/);
  const saved = renderToStaticMarkup(
    createElement(TaskDocuments, {
      detail: {
        ...detail,
        documents: [
          {
            ...docs[0],
            status: "ready",
            archivePath: "/mnt/invoice-contracts/合同.pdf",
            filename: "不单独展示的文件名.pdf",
            archivedAt: "2026-10-23T01:00:00Z",
            environment: "test-account",
            nsId: "42",
            error: "",
          },
        ],
      },
      busy: null,
      onPrepare() {},
      onRetryDeclaration() {},
      onUploadSigned() {},
    }),
  );
  assert.match(saved, /\/mnt\/invoice-contracts\/合同.pdf/);
  assert.match(saved, /<strong>SUB-200<\/strong>/);
  const savedContractTable = saved.slice(saved.indexOf("<table"), saved.indexOf("</table>") + 8);
  assert.doesNotMatch(savedContractTable, /不单独展示的文件名|test-account|归档详情|归档时间|来源环境/);
  for (const overrides of [{ busy: "saving" }, { detail: { ...detail, sourceStatus: "superseded" } }]) {
    const blocked = renderToStaticMarkup(
      createElement(TaskDocuments, {
        detail,
        busy: null,
        onPrepare() {},
        onRetryDeclaration() {},
        onUploadSigned() {},
        ...overrides,
      }),
    );
    assert.match(blocked, /<button[^>]*disabled=""[^>]*>上传回签合同<\/button>/);
  }
  const review = renderToStaticMarkup(createElement(TaskReview, { detail }));
  for (const value of ["海关审核", "财务审核", "审核版本 3", "来源已变化，须重新审核", "REAL870", "2 张"])
    assert.ok(review.includes(value), value);
  assert.match(
    renderToStaticMarkup(createElement(TaskReview, { detail: { ...detail, reviewRows: [] } })),
    /审核依据待获取/,
  );
});

test("上传窗口说明格式、大小与不覆盖规则，未选择文件时不能提交", () => {
  const html = renderToStaticMarkup(createElement(Upload, { onClose() {} }));
  assert.match(html, /批量上传回签合同/);
  assert.match(html, /PDF、JPG、PNG/);
  assert.match(html, /不会覆盖/);
  assert.match(html, /100 MB/);
  assert.match(html, /后台队列/);
  assert.match(html, /<input type="file" multiple=""/);
  assert.match(html, /<button[^>]*disabled=""[^>]*>开始上传/);
  assert.match(html, /点击选择或拖入回签合同/);
  assert.match(html, /下次打开窗口将清空本次展示/);
  assert.doesNotMatch(html, /最近任务|暂无上传任务|正在读取上传任务/);
});

test("当前结果优先展示文件和状态，成功不再占用双进度条，路径默认折叠", () => {
  const job = {
    id: "private-batch-id",
    phase: "completed",
    total: 2,
    finished: 2,
    saved: 1,
    message: "已处理 2/2 个文件，已保存 1 个",
    uploadPercent: 100,
    progressPercent: 100,
    items: [
      {
        id: "1",
        filename: "SUB-200.pdf",
        status: "saved",
        reason: "已保存到共享盘",
        orderNumber: "SUB-200",
        archivePath: "\\\\share\\SUB-200.pdf",
        canRetry: false,
      },
      {
        id: "2",
        filename: "无单号.pdf",
        status: "unmatched",
        reason: "未找到子采购单号，请核对后重试",
        orderNumber: "",
        archivePath: null,
        canRetry: true,
      },
    ],
  };
  const html = renderToStaticMarkup(
    createElement(Results, {
      job,
      index: 0,
      busy: false,
      transfers: {},
      canResume: () => false,
      onRetry() {},
    }),
  );
  assert.match(html, /已处理 2\/2 个文件，已保存 1 个/);
  assert.match(html, /已保存/);
  assert.match(html, /未识别单号/);
  assert.match(html, /重新处理/);
  assert.match(html, /<details class="itd-upload__path"><summary>查看保存位置/);
  assert.match(html, /min-width:0/);
  assert.doesNotMatch(html, /文件传输进度|后台处理进度|private-batch-id/);
  const busy = renderToStaticMarkup(
    createElement(Results, {
      job,
      index: 0,
      busy: true,
      transfers: {},
      canResume: () => false,
      onRetry() {},
    }),
  );
  assert.match(busy, /disabled=""[^>]*>重新处理/);
});

test("拖入区有可键盘访问的多文件选择框，忙碌时禁用选择", () => {
  const html = renderToStaticMarkup(
    createElement(Dropzone, {
      label: "选择合同",
      hint: "支持多选",
      accept: ".pdf",
      multiple: true,
      disabled: true,
      onFiles() {},
    }),
  );
  assert.match(html, /type="file" multiple="" accept=".pdf" disabled=""/);
  assert.match(html, /aria-label="选择合同"/);
  assert.match(html, /data-disabled="true"/);
});

test("任务上传带原任务范围，列表批量上传保留原请求，补填发票号码不丢失范围", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: JSON.parse(options.body) });
    return Response.json({ items: [] });
  });
  const files = [{ filename: "扫描件.pdf", content: "YQ==", invoiceNo: "" }];
  const signed = [{ filename: "合同.pdf", size: 5 }];
  for (const taskScope of [
    undefined,
    { taskId: "7" },
    { taskId: "7", memberIds: ["7", "9"], completed: false },
  ]) {
    await uploadApi.createSignedUpload("request", signed, taskScope);
    await invoiceApi.uploadInvoiceFiles(files, taskScope);
    const retry = [{ ...files[0], invoiceNo: "26000000000000000001" }];
    await invoiceApi.uploadInvoiceFiles(retry, taskScope);
    const extra = taskScope ? { taskScope } : {};
    assert.deepEqual(requests.splice(0), [
      {
        url: "/api/tasks/signed-contracts/upload-jobs",
        body: { requestId: "request", files: signed, ...extra },
      },
      { url: "/api/matching/invoice-files/upload", body: { files, ...extra } },
      { url: "/api/matching/invoice-files/upload", body: { files: retry, ...extra } },
    ]);
    const html = renderToStaticMarkup(createElement(Upload, { onClose() {}, taskScope }));
    assert.equal(html.includes("仅匹配当前任务内的子采购单"), !!taskScope);
  }
});

test("合并详情以当前成员为上传锚点，不使用可能已被替代的地址编号", async () => {
  const { taskUploadScope } = await server.ssrLoadModule("/src/shared/api/task-upload-scope.ts");
  assert.deepEqual(taskUploadScope("42", ["60", "61"], false), {
    taskId: "60",
    memberIds: ["60", "61"],
    completed: false,
  });
  assert.deepEqual(taskUploadScope("42", ["42"], true), {
    taskId: "42",
    memberIds: ["42"],
    completed: true,
  });
  assert.deepEqual(taskUploadScope("42"), { taskId: "42" });
  assert.deepEqual(taskUploadScope("42", [], true), { taskId: "42" });
});

test("报关资料重试与回签上传只提交必要字段，失败时返回后端原因", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) });
    return Response.json({ error: "报关资料下载接口尚未配置" }, { status: 503 });
  });
  await assert.rejects(api.prepareDeclarationDocument("12", "invoice"), /尚未配置/);
  await assert.rejects(
    uploadApi.createSignedUpload("test-request", [{ filename: "SUB-200.pdf", size: 200000 }]),
    /尚未配置/,
  );
  assert.deepEqual(calls, [
    { url: "/api/tasks/12/declaration-documents/invoice/prepare", body: {} },
    {
      url: "/api/tasks/signed-contracts/upload-jobs",
      body: { requestId: "test-request", files: [{ filename: "SUB-200.pdf", size: 200000 }] },
    },
  ]);
});

test("电商任务展示合同行并保留回签，不显示归档和报关资料", () => {
  const detail = {
    task: { businessLine: "ecommerce" },
    contractAccess: { allowed: true, reason: "" },
    contractRows: [
      {
        id: "9-1",
        orderId: "9",
        sources: [{ id: "1" }, { id: "2" }],
        orderNumber: "EC-9-1",
        filename: "1828_杭州神超.xlsx",
        name: "水杯",
        quantity: "300",
        unit: "个",
        unitPrice: "12.00",
        amount: "3600.00",
      },
      {
        id: "9-2",
        orderId: "9",
        sources: [{ id: "3" }],
        orderNumber: "EC-9-1",
        filename: "1828_杭州神超.xlsx",
        name: "水杯",
        quantity: "50",
        unit: "套",
        unitPrice: "20.00",
        amount: "1000.00",
      },
    ],
    preparation: {
      contractSummary: "合同随通知生成，不保存共享盘",
      contractsReady: true,
      declarationCount: 0,
      signedSummary: "1 份待补齐",
      signedPendingCount: 1,
      note: "电商子采购合同在发送通知时按当前子采购单实时生成；完结前需补齐回签合同。",
    },
    documents: [],
    declarationRows: [],
    signedContracts: [
      {
        orderId: "9",
        orderNumber: "POB20260424035",
        uploaded: false,
        filename: "",
        archivePath: null,
        uploadedAt: null,
        uploadedBy: "",
      },
    ],
    reasons: ["缺少供应商身份标识，暂按子采购单隔离，不能仅凭名称合并。"],
    sourceStatus: "current",
    sourceMessage: "任务按海关审核通过时冻结的应开数量与金额跟进，合同随通知生成。",
    compare: { allowed: true },
    reviewRows: [],
  };
  const html = renderToStaticMarkup(
    createElement(TaskDocuments, {
      detail,
      busy: null,
      onPrepare() {},
      onRetryDeclaration() {},
      onUploadSigned() {},
    }),
  );
  assert.match(html, /随通知生成/);
  assert.match(html, /不保存共享盘/);
  assert.match(html, /电商子采购合同行/);
  assert.match(html, /<strong title="EC-9-1">1828_杭州神超\.xlsx<\/strong>/);
  assert.equal(html.match(/预览合同/g)?.length, 1);
  assert.equal(html.match(/下载 Excel/g)?.length, 1);
  assert.match(html, /查看来源（2）/);
  assert.doesNotMatch(html, /全部下载 ZIP/);
  const grouped = renderToStaticMarkup(
    createElement(TaskDocuments, {
      busy: null,
      detail: {
        ...detail,
        grouped: true,
        contractRows: [
          ...detail.contractRows,
          { ...detail.contractRows[0], id: "10-1", orderId: "10", orderNumber: "EC-10-1" },
        ],
      },
    }),
  );
  assert.match(grouped, /全部下载 ZIP（2 份）/);
  assert.equal(grouped.match(/预览合同/g)?.length, 2);
  const blocked = renderToStaticMarkup(
    createElement(TaskDocuments, {
      busy: null,
      detail: { ...detail, contractAccess: { allowed: false, reason: "采购来源已变化" } },
    }),
  );
  assert.match(blocked, /采购来源已变化/);
  assert.match(blocked, /<button[^>]*disabled[^>]*>预览合同/);
  const legacy = renderToStaticMarkup(
    createElement(TaskDocuments, {
      busy: null,
      detail: {
        ...detail,
        contractAccess: undefined,
        contractRows: detail.contractRows.map((row) => ({
          ...row,
          filename: undefined,
          orderId: undefined,
          sources: undefined,
        })),
      },
    }),
  );
  assert.match(legacy, /水杯/);
  assert.match(legacy, /<strong title="EC-9-1">EC-9-1<\/strong>/);
  assert.match(legacy, /POB20260424035/);
  assert.match(legacy, /当前服务未返回完整的合同资料/);
  assert.match(legacy, /<button[^>]*disabled[^>]*>预览合同/);
  assert.match(legacy, /<button[^>]*disabled[^>]*>下载 Excel/);
  assert.doesNotMatch(legacy, /查看来源|全部下载 ZIP/);
  assert.match(html, /1828_杭州神超\.xlsx[\s\S]*水杯[\s\S]*个[\s\S]*300[\s\S]*12\.00[\s\S]*3,600/);
  assert.match(html, /水杯[\s\S]*套[\s\S]*50[\s\S]*20\.00/);
  assert.doesNotMatch(html, /报关资料清单|保存子采购合同到共享盘|重试保存/);
  // 回签合同仍需上传，任务完结依赖它
  assert.match(html, /POB20260424035[\s\S]*尚未上传/);
});
