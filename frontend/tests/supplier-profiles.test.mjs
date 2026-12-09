import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";
let server, api, Table, Picker, DirectoryStatus, navigation, paths, Search, pollDirectory;
let OwnerEditor, SupplierScope, ownerApi, SupplierPage;
let NotificationRecipients, useSupplierProfiles;
let ProfileStats, ConfigurationForm, configurationApi;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  api = await server.ssrLoadModule("/src/modules/task/api/supplier-group.ts");
  ({ SupplierProfileStats: ProfileStats } = await server.ssrLoadModule(
    "/src/modules/task/components/SupplierProfileStats.tsx",
  ));
  ({ SupplierConfigurationForm: ConfigurationForm } = await server.ssrLoadModule(
    "/src/modules/task/components/SupplierConfigurationForm.tsx",
  ));
  configurationApi = await server.ssrLoadModule("/src/modules/task/api/supplier-configuration.ts");
  ({ NotificationRecipients } = await server.ssrLoadModule(
    "/src/modules/task/components/NotificationRecipients.tsx",
  ));
  ({ useSupplierProfiles } = await server.ssrLoadModule("/src/modules/task/hooks/useSupplierProfiles.ts"));
  ({ SupplierProfileSearch: Search } = await server.ssrLoadModule(
    "/src/modules/task/components/SupplierProfileSearch.tsx",
  ));
  ({ SupplierProfilesTable: Table } = await server.ssrLoadModule(
    "/src/modules/task/components/SupplierProfilesTable.tsx",
  ));
  ({ navigation } = await server.ssrLoadModule("/src/app/navigation.tsx"));
  ({ WecomGroupPicker: Picker } = await server.ssrLoadModule(
    "/src/modules/task/components/WecomGroupPicker.tsx",
  ));
  ({ WecomDirectoryStatus: DirectoryStatus } = await server.ssrLoadModule(
    "/src/modules/task/components/WecomDirectoryStatus.tsx",
  ));
  ({ pollWecomDirectory: pollDirectory } = await server.ssrLoadModule(
    "/src/modules/task/components/pollWecomDirectory.ts",
  ));
  paths = await server.ssrLoadModule("/src/app/paths.ts");

  ({ SupplierOwnerEditor: OwnerEditor } = await server.ssrLoadModule(
    "/src/modules/task/components/SupplierOwnerEditor.tsx",
  ));

  ({ SupplierScope } = await server.ssrLoadModule("/src/modules/task/components/SupplierScope.tsx"));
  ({ SupplierGroupsPage: SupplierPage } = await server.ssrLoadModule(
    "/src/modules/task/pages/SupplierGroupsPage.tsx",
  ));
  ownerApi = await server.ssrLoadModule("/src/modules/task/api/supplier-owner.ts");
});
after(async () => {
  await server?.close();
});

const ownerRow = {
  supplierId: 1,
  companyId: 2,
  revision: 3,
  supplierName: "示例供应商",
  account: "prod",
  nsInternalId: "77",
  companyName: "采购抬头甲",
  groupBound: true,
  current: { id: "8", memberId: "5", memberName: "王萍", effectiveDate: "2026-11-01", revision: 3 },
  scheduled: [{ id: "9", memberName: "范宇洁", effectiveDate: "2026-12-01" }],
  status: "assigned",
};

test("供应商主列表勾选已有抬头，全选不包含尚未关联抬头的供应商", () => {
  const items = [
    {
      supplierId: "1",
      supplierName: "供应商甲",
      owners: [ownerRow, { ...ownerRow, companyId: 3, companyName: "抬头乙" }],
      notify: { enabled: true },
    },
    { supplierId: "2", supplierName: "尚无抬头", owners: [], notify: { enabled: true } },
  ];
  let chosen;
  const view = Table({
    items,
    selected: [],
    disabled: false,
    onEdit() {},
    onSelect: (ids) => {
      chosen = ids;
    },
  });
  const selection = view.props.columns.find((column) => column.key === "selection");
  selection.header.props.onChange({ target: { checked: true } });
  assert.deepEqual(chosen, ["1:2", "1:3"]);
  assert.equal(selection.render(view.props.rows[2]).props.disabled, true);
  const html = renderToStaticMarkup(
    createElement(Table, { items, selected: ["1"], disabled: false, onEdit() {}, onSelect() {} }),
  );
  for (const value of ["选择本页全部采购抬头关系", "采购抬头甲", "抬头乙", "王萍", "2026-12-01", "范宇洁"])
    assert.ok(html.includes(value));
  assert.match(html, /可横向滚动/);
});

test("不同采购抬头各占一行，群与负责人按同一抬头匹配", () => {
  const companies = [
    { id: 2, name: "采购抬头甲" },
    { id: 3, name: "采购抬头乙" },
  ];
  const item = {
    supplierId: "1",
    supplierName: "供应商甲",
    notify: { enabled: true },
    owners: [
      {
        ...ownerRow,
        companyId: 3,
        companyName: "采购抬头乙",
        current: { ...ownerRow.current, memberName: "乙负责人" },
        scheduled: [],
      },
      { ...ownerRow, current: null, status: "unassigned", scheduled: [] },
    ],
  };
  item.procurements = companies.map((company) => ({
    companyId: company.id,
    companyName: company.name,
    notify: { enabled: company.id === 2 },
    binding: { groupName: company.id === 2 ? "甲开票群" : "乙开票群", updatedAt: "2026-12-09T00:00:00Z" },
    inherited: false,
  }));
  let edited;
  const view = Table({
    items: [item],
    disabled: false,
    onEdit: (profile, companyId) => {
      edited = companyId;
    },
  });
  assert.deepEqual(
    view.props.rows.map((row) => row.key),
    ["1:2", "1:3"],
  );
  const markup = (row) =>
    renderToStaticMarkup(
      createElement(
        "div",
        null,
        view.props.columns.map((column) => createElement("span", { key: column.key }, column.render(row))),
      ),
    );
  const first = markup(view.props.rows[0]),
    second = markup(view.props.rows[1]);
  assert.match(first, /采购抬头甲/);
  assert.match(first, /甲开票群/);
  assert.match(first, /未分配/);
  assert.doesNotMatch(first, /乙负责人|乙开票群/);
  assert.match(second, /乙负责人/);
  assert.match(second, /乙开票群/);
  assert.match(second, /已关闭通知/);
  view.props.columns
    .find((column) => column.key === "actions")
    .render(view.props.rows[1])
    .props.children[0].props.onClick();
  assert.equal(edited, 3);
});

test("查询栏使用批量更换负责人入口，未选择范围时禁用", () => {
  const query = {
    businessLine: "trade",
    supplierName: "",
    groupName: "",
    owner: "",
    status: "all",
    page: 1,
    pageSize: 20,
  };
  const props = { query, busy: false, onSearch() {}, onRefresh() {}, onBatchOwners() {} };
  const empty = renderToStaticMarkup(createElement(Search, props));
  assert.match(empty, /disabled=""[^>]*>批量更换负责人/);
  const chosen = renderToStaticMarkup(createElement(Search, { ...props, selectedCount: 3 }));
  assert.match(chosen, /批量更换负责人（3）/);
  assert.doesNotMatch(chosen, /外部群导入与关联|external-groups/);
  assert.equal(paths.paths.externalGroups, undefined);
});

test("抬头配置读取必须返回对应作用域，旧后端不能退回供应商全局保存", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    urls.push(url);
    return Response.json({ companyId: 3, companyRevision: 0 });
  });
  assert.equal((await configurationApi.getSupplierConfiguration("1", "trade", undefined, 3)).companyId, 3);
  assert.match(urls[0], /companyId=3/);
  await assert.rejects(
    configurationApi.getSupplierConfiguration("1", "trade", undefined, 2),
    /采购抬头配置接口尚未更新/,
  );
});

test("供应商页面移除开票时效、统计口径和KPI提示", () => {
  const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(SupplierPage)));
  assert.doesNotMatch(html, /开票时效|统计与保存口径|人员变更可追溯|KPI|跨供应商批量调整负责人/);
  assert.match(html, /批量更换负责人/);
});

test("通知中维护供应商档案携带当前供应商，目标页直接恢复名称筛选", () => {
  for (const [supplier, grouped] of [
    ["广州吉辉电子设备有限公司", false],
    ["供应商 A&B + #设备（中国）有限公司", true],
  ]) {
    const html = renderToStaticMarkup(
      createElement(
        MemoryRouter,
        { initialEntries: ["/tasks/12?status=unbound&page=3"] },
        createElement(NotificationRecipients, {
          detail: {
            task: { supplier, company: "采购公司" },
            grouped,
            notification: { supplierGroup: null, edit: { allowed: true, reason: "" } },
          },
          draft: { groupName: "", employee: "", message: "" },
          disabled: false,
          onChange() {},
        }),
      ),
    );
    const href = html.match(/href="([^"]+)"[^>]*>维护供应商档案<\/a>/)?.[1];
    assert.ok(href);
    const target = new URL(href, "http://localhost");
    assert.equal(target.pathname, paths.paths.supplierGroups);
    assert.deepEqual([...target.searchParams], [["supplierName", supplier]]);

    let query;
    function ProfileQuery() {
      ({ query } = useSupplierProfiles());
      return createElement(Search, { query, busy: false, onSearch() {}, onRefresh() {} });
    }
    renderToStaticMarkup(
      createElement(MemoryRouter, { initialEntries: [href] }, createElement(ProfileQuery)),
    );
    assert.equal(query.supplierName, supplier);
    assert.equal(query.page, 1);
    assert.equal(query.status, "all");
    assert.equal(query.groupName, "");
    assert.equal(query.owner, "");
  }
});

test("供应商合并后仅保留业务归属选择，旧人员地址仍作为兼容入口", () => {
  assert.equal(paths.paths.supplierOwners, "/suppliers/owners");
  const html = renderToStaticMarkup(
    createElement(MemoryRouter, null, createElement(SupplierScope, { value: "owners" })),
  );
  assert.doesNotMatch(html, /供应商档案视图|aria-pressed/);
  assert.match(html, /业务归属/);
});

test("人员维护表单默认保留旧任务归属，必须先预览，不伪装保存成功", () => {
  const html = renderToStaticMarkup(
    createElement(OwnerEditor, {
      items: [ownerRow],
      options: {
        suppliers: [{ id: 1, name: "示例供应商", account: "prod" }],
        companies: [{ id: 2, name: "采购抬头甲", account: "prod" }],
        members: [{ id: 5, name: "王萍", account: "" }],
        today: "2026-11-13",
      },
      onClose() {},
      onSaved() {},
      onBusy() {},
    }),
  );
  assert.match(html, /预览变更/);
  assert.match(html, /生效日期/);
  assert.match(html, /历史归属保留/);
  assert.match(html, /同时交接这些关系下的未完成任务/);
  assert.doesNotMatch(html, /确认保存|checked=""|保存成功/);
});

test("人员关联保存绑定后端预览、版本和交接选择，冲突保留后端错误", async (t) => {
  const requests = [];
  const mock = t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: JSON.parse(options.body) });
    return Response.json({ saved: 1, transferredTasks: 0 });
  });
  const body = {
    items: [{ supplierId: 1, companyId: 2, revision: 3 }],
    memberId: 5,
    effectiveDate: "2026-11-13",
    reason: "人员交接",
    transferOpenTasks: false,
  };
  await ownerApi.previewOwnerChange(body);
  await ownerApi.saveOwnerChange(body, "a".repeat(64));
  assert.equal(requests[0].url, "/api/task/supplier-owners/preview");
  assert.deepEqual(requests[1].body, { ...body, previewToken: "a".repeat(64) });
  mock.mock.mockImplementation(async () =>
    Response.json({ error: "预览后人员或任务已变化" }, { status: 409 }),
  );
  await assert.rejects(ownerApi.saveOwnerChange(body, "a".repeat(64)), /预览后人员或任务已变化/);
});

test("供应商查询拆分三个独立输入并保留批量值，上方显示标签", () => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(Search, {
        query: {
          keyword: "",
          supplierName: "甲,乙",
          groupName: "采购群;开票群",
          owner: "张三",
          status: "all",
          page: 1,
          pageSize: 20,
        },
        busy: false,
        onSearch() {},
        onRefresh() {},
      }),
    ),
  );
  assert.equal((html.match(/type="search"/g) || []).length, 3);
  for (const label of ["供应商", "外部群", "群主"]) assert.ok(html.includes(`<span>${label}</span>`));
  assert.doesNotMatch(html, /ui-sr-only/);
  assert.match(html, /value="甲,乙"/);
  assert.match(html, /value="采购群;开票群"/);
  assert.match(html, /清空/);
});

test("供应商组合条件原样传给新模块接口，由后端搜索", async () => {
  const previous = globalThis.fetch;
  const query = {
    keyword: "",
    supplierName: "甲,乙",
    groupName: "群一;群二",
    owner: "张三\n李四",
    status: "enabled",
    page: 2,
    pageSize: 10,
  };
  globalThis.fetch = async (url, options) => {
    assert.equal(url, "/api/task/supplier-groups/profiles/query");
    assert.deepEqual(JSON.parse(options.body), query);
    return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
  };
  try {
    await api.querySupplierProfiles(query);
  } finally {
    globalThis.fetch = previous;
  }
});

test("外部群预填当前供应商名称，初始待查询且不自动访问企微", () => {
  const html = renderToStaticMarkup(
    createElement(Picker, {
      supplier: { supplierId: "32", supplierName: "浙江洪皓工贸有限公司" },
      search() {
        assert.fail("初始不应查询");
      },
      onChoose() {},
      disabled: false,
      inputRef: null,
    }),
  );
  assert.match(html, /尚未查询外部群/);
  assert.match(html, /value="浙江洪皓工贸有限公司"/);
  assert.match(html, /placeholder="浙江洪皓工贸有限公司"/);
  assert.doesNotMatch(html, /留空按供应商名称匹配/);
  assert.doesNotMatch(html, /disabled|正在|没有匹配的外部群|重新拉取/);
});
test("供应商档案在采购分组导航中，并保留旧入口兼容路径", () => {
  const section = navigation.find((item) => item.label === "采购");
  assert.equal(section.items.find((item) => item.id === "supplier-profiles").label, "供应商档案");
  assert.equal(paths.viewPath("supplier-profiles"), "/suppliers");
  assert.equal(paths.legacyPaths.taskSupplierGroups, "/tasks/supplier-groups");
});

test("群目录缓存明确标注时间、后台更新和失败，不冒充最新结果", () => {
  const render = (data) => renderToStaticMarkup(createElement(DirectoryStatus, { data }));
  assert.equal(render({}), "");
  const data = { directoryUpdatedAt: "2026-10-20T01:00:00Z", directoryStale: true };
  assert.match(render({ ...data, directoryRefreshing: true }), /后台正在更新群目录/);
  assert.match(render(data), /可能不包含最近新增或改名的群/);
  assert.match(
    render({ ...data, directoryRefreshError: "企微网络不可用" }),
    /群目录更新失败：企微网络不可用/,
  );
  assert.match(render(data), /保存时会实时核验所选群与群主/);
});

test("首次同步显示真实阶段和进度，失败不显示为零个匹配群", () => {
  const render = (data) => renderToStaticMarkup(createElement(DirectoryStatus, { data }));
  const base = { directoryHasSnapshot: false, directoryRefreshing: true };
  assert.match(render({ ...base, directoryState: "queued" }), /等待开始/);
  const listing = render({ ...base, directoryState: "listing", directoryDiscovered: 100 });
  assert.match(listing, /已发现 100 个群，总数确认中/);
  assert.doesNotMatch(listing, /progressbar|0%/);
  const details = render({
    ...base,
    directoryState: "details",
    directoryCompleted: 24,
    directoryTotal: 100,
    directoryPercent: 24,
  });
  assert.match(details, /已处理 24 \/ 100 个群/);
  assert.match(details, /aria-valuenow="24"/);
  assert.match(details, /关闭页面后仍会继续同步/);
  const failed = render({
    directoryHasSnapshot: false,
    directoryState: "failed",
    directoryRefreshError: "网络中断",
  });
  assert.match(failed, /暂无可用目录/);
  assert.doesNotMatch(failed, /当前保留上次成功/);
});

test("目录轮询串行执行，只提交一次刷新并在完成后停止", async ({ mock }) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const calls = [],
    received = [];
  let resolve;
  const stop = pollDirectory(
    (query) => {
      calls.push(query);
      return new Promise((done) => {
        resolve = done;
      });
    },
    { supplierId: "32", keyword: "采购", page: 2, refresh: true },
    (data) => received.push(data),
    (error) => assert.fail(String(error)),
  );
  try {
    mock.timers.tick(10000);
    assert.equal(calls.length, 1); // 未响应时不叠加请求。
    resolve({ directoryRefreshing: true });
    await Promise.resolve();
    mock.timers.tick(1500);
    assert.equal(calls.length, 2);
    assert.deepEqual(calls[1], { supplierId: "32", keyword: "采购", page: 2, refresh: false });
    resolve({ directoryRefreshing: false });
    await Promise.resolve();
    mock.timers.tick(10000);
    assert.equal(calls.length, 2);
    assert.equal(received.length, 2);
  } finally {
    stop();
  }
});

test("关闭或切换查询取消请求，忽略旧结果；轮询失败停止等待人工重试", async ({ mock }) => {
  mock.timers.enable({ apis: ["setTimeout"] });
  let resolve,
    signal,
    calls = 0;
  const stop = pollDirectory(
    (_, incoming) => {
      calls += 1;
      signal = incoming;
      return new Promise((done) => {
        resolve = done;
      });
    },
    { supplierId: "32", keyword: "", page: 1, refresh: false },
    () => assert.fail("已取消的结果不能覆盖新查询"),
    () => assert.fail("取消不应显示错误"),
  );
  stop();
  assert.equal(signal.aborted, true);
  resolve({ directoryRefreshing: true });
  await Promise.resolve();
  mock.timers.tick(5000);
  assert.equal(calls, 1);
  let error;
  const stopFailed = pollDirectory(
    async () => {
      throw new Error("断网");
    },
    { supplierId: "32", keyword: "", page: 1, refresh: false },
    () => assert.fail("失败不能返回成功"),
    (reason) => {
      error = reason;
    },
  );
  await Promise.resolve();
  assert.equal(error.message, "断网");
  stopFailed();
});
test("未绑定供应商也展示维护入口，已绑定展示群与群主身份", () => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(Table, {
        disabled: false,
        saving: null,
        onEdit() {},
        onNotify() {},
        items: [
          {
            supplierId: "1",
            supplierName: "未绑定公司",
            account: "prod",
            nsInternalId: "77",
            binding: null,
            notify: { enabled: true, revision: 0, updatedBy: "", updatedAt: null },
          },
          {
            supplierId: "2",
            supplierName: "已绑定公司",
            account: "prod",
            nsInternalId: "78",
            binding: {
              groupName: "外部采购群",
              chatId: "wr_test",
              employee: "张女士",
              userid: "owner1",
              enabled: true,
              updatedAt: "2026-10-16T01:00:00Z",
            },
            notify: {
              enabled: false,
              revision: 2,
              updatedBy: "user:admin",
              updatedAt: "2026-10-23T01:00:00Z",
            },
          },
        ],
      }),
    ),
  );
  // 行操作只打开同页统一配置，不再单独提交通知设置。
  assert.doesNotMatch(html, /aria-label="关闭供应商通知/);
  assert.match(html, /已关闭通知/);
  for (const text of ["未绑定公司", "尚未绑定开票群", "外部采购群", "张女士"]) assert.ok(html.includes(text));
  assert.equal((html.match(/>维护配置<\/button>/g) || []).length, 2);
});
test("匹配仅提交供应商身份；保存失败不自动重放", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) });
    return url.endsWith("/save")
      ? Response.json({ error: "配置已被修改" }, { status: 409 })
      : Response.json({ items: [], total: 0 });
  });
  await api.matchWecomGroups({ supplierId: "1", keyword: "", page: 1, refresh: false });
  assert.equal(calls[0].url, "/api/task/supplier-groups/wecom/match");
  assert.equal(calls[0].body.supplierId, "1");
  await assert.rejects(
    api.saveSupplierGroup({ supplierId: "1", chatId: "wr_test", revision: 1, enabled: true }),
    /配置已被修改/,
  );
  assert.equal(calls.length, 2);
});

test("通知开关只提交供应商、开关与版本；冲突时给出后端原因", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) });
    return Response.json({ error: "供应商通知设置已被他人修改，请刷新后重试" }, { status: 409 });
  });
  await assert.rejects(api.saveSupplierNotify("7", false, 3), /已被他人修改/);
  assert.deepEqual(calls, [
    {
      url: "/api/task/supplier-groups/profiles/notify",
      body: { supplierId: "7", enabled: false, revision: 3, businessLine: "trade" },
    },
  ]);
});

test("供应商列表从地址恢复全部、外贸、电商范围，分页请求保持范围", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (_url, options) => {
    calls.push(JSON.parse(options.body));
    return Response.json({ items: [] });
  });
  for (const businessLine of ["all", "trade", "ecommerce"]) {
    let query;
    function Probe() {
      ({ query } = useSupplierProfiles());
      return createElement(SupplierScope);
    }
    const html = renderToStaticMarkup(
      createElement(
        MemoryRouter,
        {
          initialEntries: [`/suppliers?businessLine=${businessLine}&page=2&supplierName=同名供应商`],
        },
        createElement(Probe),
      ),
    );
    assert.equal(query.businessLine, businessLine);
    assert.equal(query.page, 2);
    assert.match(html, new RegExp(`<option value="${businessLine}" selected=""`));
    await api.querySupplierProfiles(query);
    assert.equal(calls.at(-1).businessLine, businessLine);
    assert.equal(calls.at(-1).page, 2);
  }
});

test("电商供应商维护保留业务归属，人员页签与接口不串用外贸身份", async (t) => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      {
        initialEntries: ["/suppliers?businessLine=ecommerce&supplierName=同名供应商"],
      },
      createElement(SupplierScope, { value: "profiles" }),
    ),
  );
  assert.match(html, /<option value="ecommerce" selected=""/);
  for (const [value, label] of [
    ["all", "全部"],
    ["trade", "外贸"],
    ["ecommerce", "电商"],
  ])
    assert.match(html, new RegExp(`<option value="${value}"[^>]*>${label}</option>`));
  assert.doesNotMatch(html, /采购供应商维护|supplier-scope/);
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: options?.body ? JSON.parse(options.body) : null });
    return Response.json({ items: [] });
  });
  await ownerApi.getOwnerOptions(undefined, "ecommerce");
  await ownerApi.getOwnerHistory(9, 2, undefined, "ecommerce");
  await api.matchWecomGroups({
    businessLine: "ecommerce",
    supplierId: "9",
    keyword: "",
    page: 1,
    refresh: false,
  });
  await api.saveSupplierNotify("9", false, 1, "ecommerce");
  assert.equal(calls[0].url, "/api/task/supplier-owners/options?businessLine=ecommerce");
  assert.equal(calls[1].url, "/api/task/supplier-owners/9/2/history?businessLine=ecommerce");
  assert.equal(calls[2].body.businessLine, "ecommerce");
  assert.equal(calls[3].body.businessLine, "ecommerce");
});

test("电商主档不显示伪造 NS 身份，按抬头分工链接携带电商归属", () => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(Table, {
        items: [
          {
            supplierId: "9",
            supplierName: "同名供应商",
            businessLine: "ecommerce",
            account: "",
            nsInternalId: "",
            masterRevision: 1,
            binding: null,
            notify: { enabled: false, revision: 1 },
          },
        ],
        disabled: false,
        saving: null,
        onEdit() {},
        onNotify() {},
        onEditMaster() {},
      }),
    ),
  );
  assert.match(html, /电商 · 独立建档/);
  assert.match(html, /修改名称/);
  assert.match(html, /维护配置/);
  assert.doesNotMatch(html, /href=.*suppliers\/owners/);
  assert.doesNotMatch(html, /NS 供应商 ID|不生成开票任务/);
});

test("六张卡片按供应商计数并提交后端筛选条件", () => {
  const counts = { all: 8, bound: 5, unbound: 3, unassigned: 4, assigned: 4, notifyOff: 2 };
  let changed;
  const element = ProfileStats({
    counts,
    status: "assigned",
    disabled: false,
    onSearch: (patch) => {
      changed = patch;
    },
  });
  const html = renderToStaticMarkup(element);
  for (const label of [
    "全部供应商",
    "已绑定开票群",
    "未绑定开票群",
    "未分配人员",
    "已分配人员",
    "已关闭通知",
  ])
    assert.ok(html.includes(label));
  assert.equal((html.match(/aria-pressed=/g) || []).length, 6);
  element.props.children[3].props.onSelect();
  assert.deepEqual(changed, { status: "unassigned" });
  assert.match(html, /4 家/);
});

test("通知、企微群与抬头负责人共用表单，统一保存须先预览", () => {
  const html = renderToStaticMarkup(
    createElement(ConfigurationForm, {
      detail: {
        profile: {
          supplierId: "9",
          supplierName: "电商供应商",
          businessLine: "ecommerce",
          notify: { enabled: true, revision: 0 },
          binding: null,
        },
        owners: [{ ...ownerRow, businessLine: "ecommerce" }],
        options: { suppliers: [], companies: [], members: [], today: "2026-12-09" },
        manage: { allowed: true, reason: "可维护" },
      },
      busy: false,
      error: "",
      preview: null,
      onInvalidate() {},
      onPreview() {},
      onSave() {},
      onClose() {},
      searchWecom: async () => ({ items: [] }),
    }),
  );
  for (const label of ["通知供应商开票", "绑定企微群", "按采购抬头关联人员", "预览配置", "本次不交接旧任务"])
    assert.ok(html.includes(label));
  assert.doesNotMatch(html, /确认统一保存|供应商档案视图/);
  assert.match(html, /人员调整备注（选填）/);
  assert.match(html, /留空也可保存/);
  assert.doesNotMatch(html, /启用该开票群/);
  assert.match(html, /开票群随通知开关启停/);
  assert.match(html, /role="combobox"/);
  assert.equal((html.match(/type="checkbox"/g) || []).length, 1);
  assert.doesNotMatch(html, /本次调整|调整采购抬头甲的负责人/);
  const memberInput = html.match(/<input[^>]*role="combobox"[^>]*>/)?.[0];
  assert.ok(memberInput, "直接提供负责人搜索框");
  assert.doesNotMatch(memberInput, /\bdisabled\b/);
  assert.match(html, /采购部门及下级部门在职成员/);
  assert.match(html, /电商/);
  assert.doesNotMatch(html, /<label[^>]*><span>采购负责人<\/span>/);
});

test("采购负责人通过后端按姓名搜索，失败不退回全体成员", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    calls.push(url);
    return Response.json({ error: "人员读取失败" }, { status: 503 });
  });
  await assert.rejects(ownerApi.searchOwnerMembers("采购 甲"), /人员读取失败/);
  assert.deepEqual(calls, [
    "/api/task/supplier-owners/members?query=%E9%87%87%E8%B4%AD+%E7%94%B2&businessLine=trade",
  ]);
  await assert.rejects(ownerApi.searchOwnerMembers("乙", undefined, "ecommerce"), /人员读取失败/);
  assert.equal(calls[1], "/api/task/supplier-owners/members?query=%E4%B9%99&businessLine=ecommerce");
});

test("统一配置传递业务线、版本和预览令牌，失败不自动重发", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: options?.body ? JSON.parse(options.body) : null });
    return url.endsWith("/save")
      ? Response.json({ error: "配置已变化" }, { status: 409 })
      : Response.json({ previewToken: "a".repeat(64) });
  });
  const body = {
    businessLine: "ecommerce",
    supplierId: 9,
    notifyEnabled: false,
    notifyRevision: 1,
    chatId: null,
    groupEnabled: false,
    groupRevision: 0,
    ownerChanges: [],
  };
  await configurationApi.getSupplierConfiguration("9", "ecommerce");
  await configurationApi.previewSupplierConfiguration(body);
  await assert.rejects(configurationApi.saveSupplierConfiguration(body, "a".repeat(64)), /配置已变化/);
  assert.equal(calls[0].url, "/api/task/supplier-configurations/9?businessLine=ecommerce");
  assert.deepEqual(calls[1].body, body);
  assert.equal(calls[2].body.previewToken, "a".repeat(64));
  assert.equal(calls.length, 3);
});
