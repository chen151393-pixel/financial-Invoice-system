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
let ProfileStats, ConfigurationForm, configurationApi, useSupplierConfiguration;
let CreationDialog, creation, sourceApi;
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
  ({ useSupplierConfiguration } = await server.ssrLoadModule(
    "/src/modules/task/hooks/useSupplierConfiguration.ts",
  ));
  ({ SupplierCreationDialog: CreationDialog } = await server.ssrLoadModule(
    "/src/modules/task/components/SupplierCreationDialog.tsx",
  ));
  creation = await server.ssrLoadModule("/src/modules/task/hooks/useSupplierCreation.ts");
  sourceApi = await server.ssrLoadModule("/src/modules/source/api/supplier-api.ts");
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

const creationDraft = {
  name: "新供应商",
  notifyEnabled: true,
  group: null,
  memberId: "",
  effectiveDate: "",
  reason: "",
};

test("新增供应商同窗提供通知、群绑定和负责人，选填项不阻止名称建档", async (t) => {
  const html = renderToStaticMarkup(
    createElement(CreationDialog, {
      createMaster: async () => ({ supplierId: 91 }),
      onClose() {},
      onSaved() {},
    }),
  );
  for (const text of [
    "供应商名称（必填）",
    "通知开票与企微群（选填）",
    "绑定企微群",
    "采购负责人（选填）",
    "可只填写供应商名称保存",
  ])
    assert.ok(html.includes(text));
  assert.doesNotMatch(html, /required=""|建档后，在/);
  assert.match(html, /保存供应商/);
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    requests.push(url);
    return Response.json({});
  });
  await creation.saveCreatedSupplierConfiguration(91, creationDraft);
  assert.deepEqual(requests, [], "不填写配置时不依赖人员、群或配置接口成功");
});

test("未建档供应商查询真实群目录，不提交伪造的供应商 ID", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: JSON.parse(options.body) });
    return Response.json({ items: [], total: 0 });
  });
  await creation.searchCreationGroups({ supplierId: "", keyword: "新供应商", page: 2, refresh: false });
  assert.deepEqual(requests, [
    {
      url: "/api/task/supplier-groups/wecom/query",
      body: {
        keyword: "新供应商",
        page: 2,
        refresh: false,
      },
    },
  ]);
});

function creationController(createMaster, onSaved, businessLine = "ecommerce") {
  let controller;
  function Harness() {
    controller = creation.useSupplierCreation(createMaster, onSaved, businessLine);
    return null;
  }
  renderToStaticMarkup(createElement(Harness));
  return controller;
}

test("外贸复用同一新增弹窗，通知、群和负责人仍可留空", () => {
  const html = renderToStaticMarkup(
    createElement(CreationDialog, {
      businessLine: "trade",
      createMaster: async () => ({ supplierId: 92 }),
      onClose() {},
      onSaved() {},
    }),
  );
  for (const value of [
    "新增外贸供应商",
    "本地手工建档",
    "不写入 NS",
    "通知开票与企微群（选填）",
    "采购负责人（选填）",
    "输入外贸采购负责人姓名",
    "可只填写供应商名称保存",
  ])
    assert.ok(html.includes(value), value);
  assert.doesNotMatch(html, /新增电商供应商|负责电商业务|required=""/);
});

test("外贸与电商建档使用各自接口，名称及版本原样提交", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: JSON.parse(options.body) });
    return Response.json({ supplierId: 92 });
  });
  await sourceApi.saveSupplierMaster({ name: "外贸手工", revision: 0 }, "trade");
  await sourceApi.saveEcommerceSupplier({ name: "电商手工", revision: 0 });
  assert.deepEqual(requests, [
    { url: "/api/source/suppliers/trade/save", body: { name: "外贸手工", revision: 0 } },
    { url: "/api/source/suppliers/ecommerce/save", body: { name: "电商手工", revision: 0 } },
  ]);
});

test("外贸新建将业务归属传入主档与配置，默认日期取外贸后端返回值", async (t) => {
  const requests = [],
    masters = [];
  let saved = 0;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: options.body ? JSON.parse(options.body) : null });
    return Response.json(
      url.includes("?businessLine=")
        ? { options: { today: "2026-12-11" } }
        : { previewToken: "a".repeat(64) },
    );
  });
  const controller = creationController(
    async (draft, businessLine) => {
      masters.push({ draft, businessLine });
      return { supplierId: 92 };
    },
    () => {
      saved++;
    },
    "trade",
  );
  await controller.save({ ...creationDraft, group: { chatId: "trade-group" }, memberId: "3" });
  assert.deepEqual(masters, [{ draft: { name: creationDraft.name, revision: 0 }, businessLine: "trade" }]);
  assert.equal(requests[0].url, "/api/task/supplier-configurations/92?businessLine=trade");
  assert.equal(requests[1].body.businessLine, "trade");
  assert.equal(requests[1].body.chatId, "trade-group");
  assert.deepEqual(requests[1].body.ownerChanges, [
    { memberId: 3, revision: 0, effectiveDate: "2026-12-11", reason: "" },
  ]);
  assert.equal(requests[2].body.businessLine, "trade");
  assert.equal(saved, 1);
});

test("外贸仅名称建档不调用配置接口；列表区分手工与 NS 来源", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    requests.push(url);
    return Response.json({});
  });
  await creation.saveCreatedSupplierConfiguration(92, creationDraft, "trade");
  assert.deepEqual(requests, []);
  const html = renderToStaticMarkup(
    createElement(Table, {
      items: [
        {
          supplierId: "92",
          businessLine: "trade",
          supplierName: "外贸手工",
          owners: [],
          notify: { enabled: true },
          nsInternalId: "",
          account: "",
        },
      ],
      disabled: false,
      onEdit() {},
    }),
  );
  assert.match(html, /外贸 · 手工建档/);
  assert.doesNotMatch(html, /NS |电商 · 独立建档/);
});

test("建档后配置校验失败保留已建档身份，修正后重试不会重复创建供应商", async (t) => {
  let created = 0;
  let saved = 0;
  let rejectPreview = true;
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.endsWith("/preview") && rejectPreview)
      return Response.json({ error: "负责人不符合电商分工" }, { status: 400 });
    return Response.json(
      url.includes("?businessLine=")
        ? { options: { today: "2026-12-11" } }
        : { previewToken: "f".repeat(64) },
    );
  });
  const controller = creationController(
    async () => {
      created++;
      return { supplierId: 91 };
    },
    () => {
      saved++;
    },
  );
  await controller.save({ ...creationDraft, memberId: "7" });
  assert.equal(created, 1);
  assert.equal(saved, 0, "配置失败不能显示整次保存成功");
  rejectPreview = false;
  await controller.save({ ...creationDraft, memberId: "8" });
  assert.equal(created, 1, "重试只保存配置");
  assert.equal(saved, 1);
});

test("建档或配置保存结果未知时，连续提交也不会盲目重放", async (t) => {
  for (const failure of ["master", "configuration"]) {
    let creates = 0;
    let writes = 0;
    const mock = t.mock.method(globalThis, "fetch", async (url) => {
      if (url.endsWith("/save")) {
        writes++;
        return Response.json({ error: "结果需核实" }, { status: 503 });
      }
      return Response.json(
        url.includes("?businessLine=")
          ? { options: { today: "2026-12-11" } }
          : { previewToken: "f".repeat(64) },
      );
    });
    const controller = creationController(
      async () => {
        creates++;
        if (failure === "master") throw new Error("连接中断");
        return { supplierId: 91 };
      },
      () => {
        assert.fail("结果未知不能提示成功");
      },
    );
    await controller.save({ ...creationDraft, notifyEnabled: false });
    await controller.save({ ...creationDraft, notifyEnabled: false });
    assert.equal(creates, 1);
    assert.equal(writes, failure === "master" ? 0 : 1);
    mock.mock.restore();
  }
});

test("新供应商可只关闭通知，不强制选群或负责人", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: options.body ? JSON.parse(options.body) : null });
    return Response.json(
      url.includes("?businessLine=")
        ? { options: { today: "2026-12-11" } }
        : { previewToken: "b".repeat(64), supplierId: 91 },
    );
  });
  await creation.saveCreatedSupplierConfiguration(91, { ...creationDraft, notifyEnabled: false });
  assert.equal(requests.length, 3);
  assert.equal(requests[0].url, "/api/task/supplier-configurations/91?businessLine=ecommerce");
  assert.equal(requests[1].url, "/api/task/supplier-configurations/preview");
  assert.deepEqual(requests[1].body, {
    supplierId: 91,
    businessLine: "ecommerce",
    notifyEnabled: false,
    notifyRevision: 0,
    groupRevision: 0,
    chatId: null,
    ownerChanges: [],
  });
  assert.equal(requests[2].body.previewToken, "b".repeat(64));
});

test("新供应商保存真实群 ID、人员和备注，空日期使用后端当天", async (t) => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: options.body ? JSON.parse(options.body) : null });
    return Response.json(
      url.includes("?businessLine=")
        ? { options: { today: "2026-12-12" } }
        : { previewToken: "c".repeat(64) },
    );
  });
  const draft = { ...creationDraft, group: { chatId: "real-chat" }, memberId: "7", reason: "初次分工" };
  await creation.saveCreatedSupplierConfiguration(91, draft);
  assert.equal(requests[1].body.chatId, "real-chat");
  assert.deepEqual(requests[1].body.ownerChanges, [
    {
      memberId: 7,
      revision: 0,
      effectiveDate: "2026-12-12",
      reason: "初次分工",
    },
  ]);
  await creation.saveCreatedSupplierConfiguration(91, { ...draft, effectiveDate: "2026-12-15" });
  assert.equal(requests[4].body.ownerChanges[0].effectiveDate, "2026-12-15");
});

test("新建配置预览冲突时不保存；保存结果未知时不自动重放", async (t) => {
  for (const failure of ["preview", "save"]) {
    const requests = [];
    const mock = t.mock.method(globalThis, "fetch", async (url, options) => {
      requests.push({ url, body: options.body ? JSON.parse(options.body) : null });
      if (url.endsWith(`/${failure}`))
        return Response.json({ error: "请核实配置" }, { status: failure === "preview" ? 409 : 503 });
      return Response.json(
        url.includes("?businessLine=")
          ? { options: { today: "2026-12-11" }, profile: { notify: { revision: 8 } } }
          : { previewToken: "d".repeat(64) },
      );
    });
    await assert.rejects(
      creation.saveCreatedSupplierConfiguration(91, { ...creationDraft, notifyEnabled: false }),
      /请核实配置/,
    );
    assert.equal(requests.length, failure === "preview" ? 2 : 3);
    assert.equal(requests[1].body.notifyRevision, 0, "不会读取并接受并发维护后的版本作为覆盖许可");
    mock.mock.restore();
  }
});

const ownerRow = {
  supplierId: 1,
  revision: 3,
  supplierName: "示例供应商",
  account: "prod",
  nsInternalId: "77",
  groupBound: true,
  current: { id: "8", memberId: "5", memberName: "王萍", effectiveDate: "2026-11-01", revision: 3 },
  scheduled: [{ id: "9", memberName: "范宇洁", effectiveDate: "2026-12-01" }],
  status: "assigned",
};

test("供应商主列表按供应商勾选，全选不包含没有人员关系行的供应商", () => {
  const items = [
    {
      supplierId: "1",
      supplierName: "供应商甲",
      businessLine: "ecommerce",
      owners: [
        ownerRow,
        { ...ownerRow, purchaseTitle: "上海绎视数码科技有限公司" },
        {
          ...ownerRow,
          purchaseTitle: "上海毅烁供应链管理有限公司",
          current: { ...ownerRow.current, memberId: "8", memberName: "王静-采购" },
        },
      ],
      notify: { enabled: true },
    },
    { supplierId: "2", supplierName: "尚无人员关系", owners: [], notify: { enabled: true } },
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
  assert.deepEqual(chosen, ["1"]);
  assert.equal(selection.render(view.props.rows[1]).props.disabled, true);
  const html = renderToStaticMarkup(
    createElement(Table, { items, selected: ["1"], disabled: false, onEdit() {}, onSelect() {} }),
  );
  for (const value of [
    "选择本页全部供应商",
    "上海绎视数码科技有限公司：王萍",
    "上海毅烁供应链管理有限公司：王静-采购",
    "其他抬头：王萍",
  ])
    assert.ok(html.includes(value));
  assert.doesNotMatch(html, /默认：|已分配|未分配|待生效|2026-12-01|范宇洁/);
  assert.match(html, /可横向滚动/);
});

test("一供应商一行，群与负责人按供应商级匹配", () => {
  const item = {
    supplierId: "1",
    supplierName: "供应商甲",
    notify: { enabled: false },
    binding: { groupName: "甲开票群", enabled: true, employee: "群主甲", updatedAt: "2026-12-09T00:00:00Z" },
    owners: [{ ...ownerRow, current: null, status: "unassigned", scheduled: [] }],
  };
  let edited;
  const view = Table({
    items: [item],
    disabled: false,
    onEdit: (profile) => {
      edited = profile.supplierId;
    },
  });
  assert.deepEqual(
    view.props.rows.map((row) => row.key),
    ["1"],
  );
  const markup = (row) =>
    renderToStaticMarkup(
      createElement(
        "div",
        null,
        view.props.columns.map((column) => createElement("span", { key: column.key }, column.render(row))),
      ),
    );
  const row = markup(view.props.rows[0]);
  assert.match(row, /甲开票群/);
  const ownerColumn = view.props.columns.find((column) => column.key === "owner");
  assert.equal(ownerColumn.render(view.props.rows[0]), "—");
  assert.equal(ownerColumn.render({ profile: { ...item, owners: [ownerRow] }, owner: ownerRow }), "王萍");
  assert.match(row, /已关闭通知/);
  assert.doesNotMatch(row, /王萍/);
  view.props.columns
    .find((column) => column.key === "actions")
    .render(view.props.rows[0])
    .props.children[0].props.onClick();
  assert.equal(edited, "1");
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

test("供应商配置读取按供应商定位，不再携带抬头参数", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    urls.push(url);
    return Response.json({ profile: {}, owners: [], options: {}, manage: { allowed: true, reason: "" } });
  });
  await configurationApi.getSupplierConfiguration("1", "trade");
  assert.equal(urls[0], "/api/task/supplier-configurations/1?businessLine=trade");
  assert.doesNotMatch(urls[0], /companyId/);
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
  assert.match(html, /同时交接这些供应商的未完成任务/);
  assert.doesNotMatch(html, /采购抬头|确认保存|checked=""|保存成功/);
});

test("人员关联保存绑定后端预览、版本和交接选择，冲突保留后端错误", async (t) => {
  const requests = [];
  const mock = t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: JSON.parse(options.body) });
    return Response.json({ saved: 1, transferredTasks: 0 });
  });
  const body = {
    items: [{ supplierId: 1, revision: 3 }],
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

test("供应商档案从网址恢复负责人和群主两个独立筛选条件", () => {
  const html = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      {
        initialEntries: [
          "/suppliers?supplierName=甲,乙&groupName=采购群;开票群&owner=张三&purchaseOwner=王萍,李四",
        ],
      },
      createElement(function ProfileQuery() {
        const { query } = useSupplierProfiles();
        return createElement(Search, { query, busy: false, onSearch() {}, onRefresh() {} });
      }),
    ),
  );
  assert.equal((html.match(/type="search"/g) || []).length, 4);
  for (const label of ["供应商", "外部群", "群主", "负责人"])
    assert.ok(html.includes(`<span>${label}</span>`));
  assert.match(html, /name="owner"[^>]*value="张三"/);
  assert.match(html, /name="purchaseOwner"[^>]*value="王萍,李四"/);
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
    purchaseOwner: "王萍,范宇洁",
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
  await ownerApi.getOwnerHistory(9, undefined, "ecommerce");
  await api.matchWecomGroups({
    businessLine: "ecommerce",
    supplierId: "9",
    keyword: "",
    page: 1,
    refresh: false,
  });
  await api.saveSupplierNotify("9", false, 1, "ecommerce");
  assert.equal(calls[0].url, "/api/task/supplier-owners/options?businessLine=ecommerce");
  assert.equal(calls[1].url, "/api/task/supplier-owners/9/history?businessLine=ecommerce");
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
          {
            supplierId: "10",
            supplierName: "NS 外贸供应商",
            businessLine: "trade",
            account: "test-account",
            nsInternalId: "10799",
            masterRevision: 1,
            binding: null,
            notify: { enabled: true, revision: 0 },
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
  assert.match(html, /NS 10799/);
  assert.equal((html.match(/修改名称/g) || []).length, 2);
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

test("通知、企微群与负责人共用表单，底部直接确认保存", () => {
  const render = (owners) =>
    renderToStaticMarkup(
      createElement(ConfigurationForm, {
        detail: {
          profile: {
            supplierId: "9",
            supplierName: "电商供应商",
            businessLine: "ecommerce",
            notify: { enabled: true, revision: 0 },
            binding: null,
          },
          owners,
          options: { suppliers: [], members: [], today: "2026-12-09" },
          manage: { allowed: true, reason: "可维护" },
        },
        busy: false,
        error: "",
        needsVerification: false,
        onSave() {},
        onClose() {},
        searchWecom: async () => ({ items: [] }),
      }),
    );
  const defaultOwner = { ...ownerRow, businessLine: "ecommerce" };
  const html = render([defaultOwner]);
  for (const label of ["通知供应商开票", "绑定企微群", "采购负责人"]) assert.ok(html.includes(label));
  assert.match(html, /type="submit"[^>]*ui-button--primary[^>]*>保存配置<\/button>/);
  assert.doesNotMatch(html, /预览配置|配置变更预览|确认统一保存|供应商档案视图/);
  assert.match(html, /人员调整备注（选填）/);
  assert.match(html, /留空也可保存/);
  assert.doesNotMatch(html, /启用该开票群/);
  assert.match(html, /开票群随通知开关启停/);
  assert.match(html, /role="combobox"/);
  assert.equal((html.match(/type="checkbox"/g) || []).length, 1);
  assert.doesNotMatch(html, /本次调整|按采购抬头关联人员|调整采购抬头甲的负责人/);
  const memberInput = html.match(/<input[^>]*role="combobox"[^>]*>/)?.[0];
  assert.ok(memberInput, "直接提供负责人搜索框");
  assert.doesNotMatch(memberInput, /\bdisabled\b/);
  assert.match(html, /aria-label="展开负责人选项" aria-expanded="false"/);
  assert.match(html, /采购部门及下级部门在职成员/);
  assert.match(html, /电商/);
  assert.doesNotMatch(html, /<label[^>]*><span>采购负责人<\/span>/);
  assert.doesNotMatch(html, /<select|供应商默认分工/);
  const available = {
    ...defaultOwner,
    purchaseTitle: "上海绎色数码科技有限公司",
    current: null,
    scheduled: [],
  };
  const ordinary = render([defaultOwner, available]);
  assert.match(ordinary, /新增抬头/);
  assert.doesNotMatch(ordinary, /<select|供应商默认分工/);
  const scoped = render([
    { ...defaultOwner, current: null, scheduled: [] },
    { ...defaultOwner, purchaseTitle: "上海绎视数码科技有限公司" },
    available,
  ]);
  assert.match(scoped, /<select[^>]*>[\s\S]*供应商默认分工[\s\S]*上海绎视数码科技有限公司/);
  assert.match(scoped, /更换抬头/);
  assert.match(scoped, /取消该抬头分工/);
  assert.doesNotMatch(scoped, /上海毅烁供应链管理有限公司|上海绎色数码科技有限公司|上海泽尔电子商务有限公司/);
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

test("一次确认完成校验和保存，成功才回调，结果未知时阻止重发", async (t) => {
  const calls = [];
  let fail = false;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: options?.body ? JSON.parse(options.body) : null });
    return url.endsWith("/save")
      ? fail
        ? Response.json({ error: "保存结果待核实" }, { status: 503 })
        : Response.json({ supplierId: 9, message: "配置已保存" })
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
  let controller;
  const saved = [];
  function Harness() {
    controller = useSupplierConfiguration("9", "ecommerce", (message) => saved.push(message));
    return null;
  }
  renderToStaticMarkup(createElement(Harness));
  await Promise.all([controller.save(body), controller.save(body)]);
  assert.deepEqual(calls, [
    { url: "/api/task/supplier-configurations/preview", body },
    { url: "/api/task/supplier-configurations/save", body: { ...body, previewToken: "a".repeat(64) } },
  ]);
  assert.deepEqual(saved, ["配置已保存"]);

  fail = true;
  await controller.save(body);
  await controller.save(body);
  assert.equal(calls.length, 4);
  assert.deepEqual(saved, ["配置已保存"]);
});
