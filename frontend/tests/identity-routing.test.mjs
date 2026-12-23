import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { matchRoutes, MemoryRouter, Navigate } from "react-router";
import { createServer } from "vite";

let server, navigation, identityRoutes, LoginPage, PasswordLoginForm, SessionContext, ImportedDirectory;
let RolePageForm, RequirePage, AccessDeniedPage, WorkspaceFrame, menu, pagePaths, identityApi;
let Sidebar, SidebarExpansionProvider;
let MemberBusinessAssignments;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  navigation = await server.ssrLoadModule("/src/modules/identity/login-navigation.ts");
  ({ identityRoutes } = await server.ssrLoadModule("/src/modules/identity/routes.tsx"));
  ({ LoginPage } = await server.ssrLoadModule("/src/modules/identity/pages/LoginPage.tsx"));
  ({ PasswordLoginForm } = await server.ssrLoadModule(
    "/src/modules/identity/components/PasswordLoginForm.tsx",
  ));
  ({ SessionContext } = await server.ssrLoadModule("/src/modules/identity/session-context.ts"));
  ({ ImportedDirectory } = await server.ssrLoadModule(
    "/src/modules/identity/components/ImportedDirectory.tsx",
  ));
  ({ RolePageForm } = await server.ssrLoadModule("/src/modules/identity/components/RolePageForm.tsx"));
  ({ RequirePage } = await server.ssrLoadModule("/src/modules/identity/RequirePage.tsx"));
  ({ default: AccessDeniedPage } = await server.ssrLoadModule("/src/app/AccessDeniedWorkspacePage.tsx"));
  ({ AppFrame: WorkspaceFrame } = await server.ssrLoadModule("/src/app/WorkspaceFrame.tsx"));
  ({ Sidebar, SidebarExpansionProvider } = await server.ssrLoadModule("/src/shared/components/Sidebar.tsx"));
  ({ navigation: menu } = await server.ssrLoadModule("/src/app/navigation.tsx"));
  pagePaths = await server.ssrLoadModule("/src/app/paths.ts");
  identityApi = await server.ssrLoadModule("/src/modules/identity/api.ts");
  ({ MemberBusinessAssignments } = await server.ssrLoadModule(
    "/src/modules/identity/components/MemberBusinessAssignments.tsx",
  ));
});
after(async () => {
  await server?.close();
});

test("删除过期成员只提交服务端签发的请求号，冲突不重发，未确认不报成功", async (t) => {
  const calls = [];
  const requestId = "a".repeat(64);
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, method: options.method, body: JSON.parse(options.body) });
    if (calls.length === 1) return Response.json({ error: "成员已变化" }, { status: 409 });
    return Response.json({ deleted: calls.length === 3 });
  });
  await assert.rejects(identityApi.deleteUser(7, requestId), /成员已变化/);
  assert.deepEqual(calls, [{ url: "/api/identity/users/7/delete", method: "POST", body: { requestId } }]);
  await assert.rejects(identityApi.deleteUser(7, requestId), /未收到删除确认/);
  await identityApi.deleteUser(7, requestId);
});

test("负责业务随角色状态一并提交，冲突不自动重发", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, body: options?.body ? JSON.parse(options.body) : null });
    return Response.json({ error: "分工已变化" }, { status: 409 });
  });
  await assert.rejects(
    identityApi.saveUserAccess(7, ["purchaser"], true, false, "a".repeat(64), {
      businessLines: ["ecommerce"],
      revision: 3,
    }),
    /分工已变化/,
  );
  assert.deepEqual(calls, [
    {
      url: "/api/identity/users/7/access",
      body: {
        roles: ["purchaser"],
        customRoles: true,
        enabled: false,
        version: "a".repeat(64),
        business: { businessLines: ["ecommerce"], revision: 3 },
      },
    },
  ]);
});

test("业务分工只收集草稿，沿用统一保存入口", () => {
  const props = {
    id: 7,
    detail: { dutyType: "purchase", dutyLabel: "采购", businessLines: ["trade"], allowed: true },
    lines: ["trade"],
    disabled: false,
    onChange() {},
  };
  const html = renderToStaticMarkup(createElement(MemberBusinessAssignments, props));
  assert.match(html, /<legend>负责业务<\/legend>/);
  assert.match(html, /负责业务 · 外贸/);
  assert.match(html, /负责业务 · 电商/);
  assert.doesNotMatch(html, /负责业务分工|岗位类型|飞书部门|一并保存|负责人候选/);
  assert.doesNotMatch(html, /保存业务分工|重新读取分工|<button/);
  assert.equal((html.match(/checked=""/g) || []).length, 1);
});

test("旧成员接口缺少业务详情时明确提示更新后端", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json({ id: 7, name: "测试成员" }));
  await assert.rejects(identityApi.getUserAccess(7), /成员配置接口尚未更新，请重启后端/);
});

test("侧栏子菜单默认收起，有折叠按钮并标识当前页", () => {
  const props = {
    groups: menu,
    activeId: "settlement",
    activeChildId: "settlement-direct",
    onNavigate() {},
    onNavigateChild() {},
    brand: { mark: "N", title: "发票对账平台", subtitle: "Finance Hub" },
  };
  const html = renderToStaticMarkup(
    createElement(SidebarExpansionProvider, null, createElement(Sidebar, props)),
  );
  assert.match(html, /aria-current="location" aria-expanded="false" aria-controls="[^"]+"/);
  assert.match(html, /role="group" aria-label="结汇对账子页面" hidden=""/);
  assert.match(html, /app-sidebar__chevron/);
  assert.match(html, /aria-current="page" aria-label="直接收汇明细"/);

  const parentOnly = renderToStaticMarkup(createElement(Sidebar, { ...props, onNavigateChild: undefined }));
  assert.doesNotMatch(parentOnly, /aria-expanded|app-sidebar__children/);
});

test("旧后端缺少部门筛选字段时保留部门导航并明确提示，不冒充空部门", () => {
  const departments = [{ id: 1, openDepartmentId: "finance", name: "财务部", path: "财务部", roles: [] }];
  const markup = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(ImportedDirectory, {
        data: { departments, roles: [] },
        department: "finance",
        onSelect() {},
        onSaved: async () => {},
      }),
    ),
  );
  assert.match(markup, /财务部/);
  assert.match(markup, /后端版本尚未更新/);
  assert.match(markup, /财务部 · 已导入员工/);
});

test("新后端明确返回空部门列表时不退回完整部门，也不提示版本错误", () => {
  const departments = [
    { id: 1, openDepartmentId: "empty", name: "未导入部门", path: "未导入部门", roles: [] },
  ];
  const markup = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(ImportedDirectory, {
        data: { departments, importedDepartments: [], roles: [] },
        department: "",
        onSelect() {},
        onSaved: async () => {},
      }),
    ),
  );
  assert.doesNotMatch(markup, /未导入部门|后端版本尚未更新/);
  assert.match(markup, /全部已导入员工/);
});

test("人员页仅显示后端三个分组，隐藏完整组织上级且空分组仍可查询", () => {
  const data = {
    departments: [
      { id: 1, openDepartmentId: "other", name: "总经办", path: "总经办", roles: [] },
      { id: 2, openDepartmentId: "purchase", name: "采购组", path: "供应链部 / 采购组", roles: [] },
    ],
    directoryGroups: [
      { key: "purchase", label: "采购组", departmentIds: [2] },
      { key: "finance", label: "财务部", departmentIds: [] },
      { key: "intelligence", label: "数字与智能化部", departmentIds: [] },
    ],
    roles: [],
  };
  const markup = renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(ImportedDirectory, {
        data,
        department: "purchase",
        onSelect() {},
        onSaved: async () => {},
      }),
    ),
  );
  assert.match(markup, /采购组 · 已导入员工/);
  assert.match(markup, /全部成员/);
  assert.match(markup, />财务部</);
  assert.match(markup, />数字与智能化部</);
  assert.doesNotMatch(markup, /总经办|供应链部/);
  assert.match(markup, /设置部门默认角色/);
});

test("成员分组查询由后端筛选，包含查询词和分页而非前端过滤", async (t) => {
  let request;
  t.mock.method(globalThis, "fetch", async (url) => {
    request = new URL(url, "https://example.invalid");
    return Response.json({ items: [], total: 0, page: 2, pageSize: 50, pageCount: 1 });
  });
  await identityApi.queryAccessUsers("张", "", 2, "purchase");
  assert.equal(request.searchParams.get("directory_group"), "purchase");
  assert.equal(request.searchParams.get("query"), "张");
  assert.equal(request.searchParams.get("page"), "2");
  assert.equal(request.searchParams.has("department_id"), false);
});

const render = (overrides = {}) =>
  renderToStaticMarkup(
    createElement(
      MemoryRouter,
      { initialEntries: ["/login"] },
      createElement(
        SessionContext,
        {
          value: {
            phase: "login",
            busy: false,
            error: "",
            signIn: async () => {},
            signOut: async () => {},
            retry() {},
            ...overrides,
          },
        },
        createElement(LoginPage),
      ),
    ),
  );

test("登录页只注册在独立 /login 路由，任务详情不是登录页", () => {
  assert.equal(matchRoutes(identityRoutes, "/login")[0].route.path, "/login");
  assert.equal(matchRoutes(identityRoutes, "/tasks/1"), null);
});

test("原业务地址由路由状态保存，登录地址固定为 /login", () => {
  const destination = "/tasks/1?tab=history&keyword=合同#documents";
  assert.equal(identityRoutes[0].path, "/login");
  assert.equal(navigation.getLoginDestination({ from: destination }), destination);
  for (const state of [null, undefined, {}, { from: 1 }, "/tasks/1"]) {
    assert.equal(navigation.getLoginDestination(state), "/workbench");
  }
});

test("登录回跳拒绝外部地址、登录循环和无效地址", () => {
  const unsafe = [
    "",
    "https://evil.invalid/tasks",
    "//evil.invalid",
    "javascript:alert(1)",
    "/login",
    "/login?next=/login",
    "/LOGIN/",
    "/%6cogin",
    "/tasks/../login",
    "/%zz",
    "/\\evil.invalid",
    "/tasks/1\n",
  ];
  for (const value of unsafe) {
    assert.equal(navigation.getLoginDestination({ from: value }), "/workbench", value);
  }
});

test("应急登录表单保留标签、密码自动填充，提交中禁用控件", () => {
  const markup = renderToStaticMarkup(
    createElement(PasswordLoginForm, { busy: true, error: "用户名或密码错误", onSubmit() {} }),
  );
  assert.match(markup, /for="identity-username">用户名<\/label>/);
  assert.match(markup, /for="identity-password">密码<\/label>/);
  assert.match(markup, /autoComplete="current-password"/);
  assert.match(markup, /aria-describedby="identity-feedback"/);
  assert.match(markup, /正在登录/);
  assert.match(markup, /aria-label="显示密码"/);
  assert.match(markup, /aria-controls="identity-password"/);
  assert.equal((markup.match(/disabled=""/g) ?? []).length, 4);
});

test("登录页先读取后端登录方式，读取完成前不展示可提交表单，并显示后端错误", () => {
  const markup = render({ error: "用户名或密码错误" });
  assert.match(markup, /role="alert">用户名或密码错误/);
  assert.match(markup, /正在读取登录方式/);
  assert.doesNotMatch(markup, /<form/);
});

test("检查会话的加载与失败状态不展示可提交表单", () => {
  const loading = render({ phase: "loading" });
  assert.match(loading, /role="status"/);
  assert.doesNotMatch(loading, /<form/);
  const failed = render({ phase: "error", error: "无法连接服务" });
  assert.match(failed, /无法连接服务/);
  assert.match(failed, /重新检查会话/);
  assert.doesNotMatch(failed, /<form/);
});

const withUser = (pages, child, workspace = {}) =>
  renderToStaticMarkup(
    createElement(
      MemoryRouter,
      null,
      createElement(
        SessionContext,
        {
          value: {
            phase: "ready",
            user: {
              name: "测试成员",
              kind: "feishu",
              roles: [],
              pages,
              canManageAccess: false,
              ...workspace,
            },
            busy: false,
            error: "",
            signOut: async () => {},
          },
        },
        child,
      ),
    ),
  );

test("电商财务核对入口可独立加载，开票跟进按页面授权显示", async () => {
  const { default: Workspace } = await server.ssrLoadModule("/src/app/EcommerceReviewWorkspacePage.tsx");
  const page = createElement(RequirePage, { view: "ecommerce-finance" }, createElement(Workspace));
  const scope = { activeLine: "ecommerce", accessLines: ["ecommerce"] };
  const financeOnly = withUser(["ecommerce-finance"], page, scope);
  assert.match(financeOnly, /电商报关单/);
  assert.doesNotMatch(financeOnly, /开票跟进/);
  const withTasks = withUser(["ecommerce-finance", "invoice-followup"], page, scope);
  assert.match(withTasks, /电商报关单/);
  assert.match(withTasks, /开票跟进/);
  assert.doesNotMatch(withUser(["invoice-followup"], page, scope), /电商报关单/);
});

test("页面守卫信任后端页面列表，不因角色名称或缺失字段放行", () => {
  const child = createElement(RequirePage, { view: "finance" }, createElement("p", null, "受保护的财务数据"));
  assert.match(withUser(["finance"], child), /受保护的财务数据/);
  assert.doesNotMatch(withUser(["invoices"], child), /受保护的财务数据/);
  assert.doesNotMatch(withUser(undefined, child), /受保护的财务数据/);
  assert.equal(pagePaths.homePath(["pl"]), "/access-denied");
  assert.equal(pagePaths.homePath(["finance", "invoices"]), "/review");
  assert.equal(pagePaths.homePath([]), "/access-denied");
});

test("业务端切换保留有权访问的栏目，详情回列表，财务核对双向对应", () => {
  const { workspaceSwitchPath: switchPath } = pagePaths;
  for (const [id, current, expected] of [
    ["customs-match", "/review/customs", "/review/customs"],
    ["invoice-recovery", "/invoice-recovery", "/invoice-recovery"],
    ["invoice-followup", "/tasks/495", "/tasks"],
    ["invoice-followup", "/tasks/supplier/495", "/tasks"],
    ["supplier-profiles", "/suppliers", "/suppliers"],
    ["invoices", "/invoices", "/invoices"],
    ["match", "/matching/123", "/matching"],
    ["writeback", "/writeback/123", "/writeback"],
    ["sync", "/sync/logistics", "/sync/logistics"],
    ["access", "/settings/access/roles", "/settings/access/roles"],
  ]) {
    assert.equal(switchPath(id, current, ["workbench", id]), expected);
  }
  assert.equal(switchPath("finance", "/review", ["workbench", "ecommerce-finance"]), "/review/ecommerce");
  assert.equal(switchPath("ecommerce-finance", "/review/ecommerce", ["workbench", "finance"]), "/review");
});

test("目标端没有对应栏目权限时按目标端可见页面回退", () => {
  const { workspaceSwitchPath: switchPath } = pagePaths;
  assert.equal(switchPath("settlement", "/settlement/overview", ["workbench"]), "/workbench");
  assert.equal(switchPath("finance", "/review", ["invoice-followup"]), "/tasks");
  assert.equal(switchPath("writeback", "/writeback/1", []), "/access-denied");
});

// SSR 不执行 Navigate 的副作用，直接捕获页面在真实会话上下文中返回的跳转目标。
function renderDestination(pages, Component, props = {}) {
  let redirect;
  function CaptureDestination() {
    const element = Component(props);
    if (element.type === Navigate) {
      redirect = { to: element.props.to, replace: element.props.replace };
      return null;
    }
    return element;
  }
  const markup = withUser(pages, createElement(CaptureDestination));
  return { redirect, markup };
}

test("默认首页优先总体工作台，不受后端页面列表顺序影响", () => {
  const pages = ["invoice-followup", "sync", "workbench"];
  assert.equal(pagePaths.homePath(pages), "/workbench");
  assert.deepEqual(renderDestination(pages, LoginPage).redirect, { to: "/workbench", replace: true });
});

test("未授权页面自动返回总体工作台，已授权页面继续显示", () => {
  const props = { view: "finance", children: createElement("p", null, "财务页面内容") };
  const denied = renderDestination(["invoice-followup", "workbench"], RequirePage, props);
  assert.deepEqual(denied.redirect, { to: "/workbench", replace: true });
  assert.doesNotMatch(denied.markup, /财务页面内容/);
  const allowed = renderDestination(["finance", "workbench"], RequirePage, props);
  assert.equal(allowed.redirect, undefined);
  assert.match(allowed.markup, /财务页面内容/);
});

test("已停留在无权限地址的账号自动回首页，无页面权限时不循环跳转", () => {
  assert.deepEqual(renderDestination(["sync", "workbench"], AccessDeniedPage).redirect, {
    to: "/workbench",
    replace: true,
  });
  assert.deepEqual(renderDestination(["customs-match"], AccessDeniedPage).redirect, {
    to: "/review/customs",
    replace: true,
  });
  const noPages = renderDestination([], AccessDeniedPage);
  assert.equal(noPages.redirect, undefined);
  assert.match(noPages.markup, /尚未分配可访问页面/);
  assert.equal(renderDestination(undefined, AccessDeniedPage).redirect, undefined);
  assert.deepEqual(renderDestination([], RequirePage, { view: "workbench" }).redirect, {
    to: "/access-denied",
    replace: true,
  });
});

test("共用侧栏只展示授权页面并隐藏空分组，NS 回写归采购", () => {
  const markup = withUser(
    ["writeback"],
    createElement(WorkspaceFrame, {
      groups: menu,
      activeId: "writeback",
      onNavigate() {},
      title: "测试页面",
    }),
  );
  assert.match(markup, /NS 回写/);
  assert.match(markup, /app-sidebar__label">采购/);
  assert.doesNotMatch(markup, /app-sidebar__label">系统|财务核对|人员与权限/);
  assert.equal(menu.filter((group) => group.items.some((item) => item.id === "writeback"))[0].label, "采购");
});

test("角色权限表展示实际选中值，管理员锁定、空权限不伪装默认授权", () => {
  const pages = [
    { code: "finance", label: "财务核对", group: "财务", description: "核对来源", assignable: true },
    {
      code: "access",
      label: "人员与权限",
      group: "系统",
      description: "管理成员角色与页面权限",
      assignable: true,
    },
  ];
  const renderRole = (role) =>
    renderToStaticMarkup(
      createElement(RolePageForm, {
        role,
        pages,
        onSave: async () => role,
        onReload: async () => {},
        onBusy() {},
      }),
    );
  const editable = renderRole({ code: "finance", label: "财务专员", pages: [], revision: 2, editable: true });
  assert.match(editable, /此角色没有可访问页面/);
  assert.match(editable, /保存页面权限/);
  assert.equal((editable.match(/disabled=""/g) ?? []).length, 2);
  assert.match(editable, /已保存配置/);
  assert.match(editable, /当前显示已保存的页面权限/);
  assert.doesNotMatch(editable, /checked=""/);
  const admin = renderRole({
    code: "admin",
    label: "系统管理员",
    pages: ["finance", "access"],
    revision: 0,
    editable: false,
  });
  assert.equal((admin.match(/disabled=""/g) ?? []).length, 2);
  assert.equal((admin.match(/checked=""/g) ?? []).length, 2);
  assert.doesNotMatch(admin, /保存页面权限/);
});

test("权限保存仅提交勾选、角色来源和后端版本，失败不会伪装成功", async (t) => {
  const requests = [];
  const mock = t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, body: JSON.parse(options.body) });
    return Response.json({ saved: true });
  });
  await identityApi.saveRolePages("finance", ["finance"], 3);
  await identityApi.saveUserAccess(5, ["purchaser"], false, true, "a".repeat(64));
  assert.deepEqual(requests[0], {
    url: "/api/identity/role-pages/finance",
    body: { pages: ["finance"], revision: 3 },
  });
  assert.deepEqual(requests[1].body, {
    roles: ["purchaser"],
    customRoles: false,
    enabled: true,
    version: "a".repeat(64),
  });
  mock.mock.mockImplementation(async () =>
    Response.json({ error: "权限已变化，请重新读取" }, { status: 409 }),
  );
  await assert.rejects(identityApi.saveRolePages("finance", [], 3), /权限已变化/);
});

test("单端展示当前端，双端可切换，未授权不渲染业务入口", () => {
  const frame = createElement(WorkspaceFrame, {
    groups: menu,
    activeId: "invoice-followup",
    onNavigate() {},
    title: "开票跟进",
  });
  const single = withUser(["invoice-followup"], frame, {
    activeLine: "ecommerce",
    accessLines: ["ecommerce"],
  });
  assert.match(single, /电商端/);
  assert.doesNotMatch(single, /外贸端|NS 回写|当前业务端/);
  const both = withUser(["workbench", "finance"], frame, {
    activeLine: "trade",
    accessLines: ["trade", "ecommerce"],
  });
  assert.match(
    both,
    /<div class="platform-frame__header-controls" role="group" aria-label="页面筛选"><\/div><div class="ui-segmented" role="group" aria-label="当前业务端">/,
  );
  assert.match(both, /外贸端/);
  assert.match(both, /电商端/);
  assert.doesNotMatch(withUser([], frame, { accessLines: [] }), /电商端|外贸端|NS 回写/);
});

test("仅系统管理员显示建号入口，账号支持修改密码", () => {
  const render = (canCreateAccount) =>
    renderToStaticMarkup(
      createElement(
        MemoryRouter,
        null,
        createElement(ImportedDirectory, {
          data: {
            departments: [],
            importedDepartments: [],
            directoryGroups: [],
            roles: [],
            canCreateAccount,
          },
          department: "",
          onSelect() {},
          onSaved: async () => {},
        }),
      ),
    );
  assert.match(render(true), /新建账号/);
  assert.doesNotMatch(render(false), /新建账号/);
  assert.match(
    renderToStaticMarkup(
      createElement(PasswordLoginForm, { local: true, busy: false, error: "", onSubmit() {} }),
    ),
    /修改密码/,
  );
  assert.doesNotMatch(
    renderToStaticMarkup(createElement(PasswordLoginForm, { busy: false, error: "", onSubmit() {} })),
    /修改密码/,
  );
});

test("两端财务主管都显示导入海关回执，采购主管只见采购菜单", async () => {
  const { default: CustomsPage } = await server.ssrLoadModule("/src/app/CustomsMatchWorkspacePage.tsx");
  const financePages = ["workbench", "customs-match", "invoices", "match", "invoice-followup", "writeback"];
  const purchasePages = [
    "workbench",
    "invoice-recovery",
    "invoice-followup",
    "supplier-profiles",
    "writeback",
  ];
  for (const activeLine of ["trade", "ecommerce"]) {
    const scope = { activeLine, accessLines: [activeLine] };
    const review = activeLine === "trade" ? "finance" : "ecommerce-finance";
    const finance = withUser([...financePages, review], createElement(CustomsPage), {
      ...scope,
      canImportCustoms: true,
    });
    assert.match(finance, /<button[^>]*>导入海关回执<\/button>/);
    assert.match(finance, activeLine === "trade" ? /外贸财务核对/ : /电商财务核对/);
    const hidden = withUser([...financePages, review], createElement(CustomsPage), {
      ...scope,
      canImportCustoms: false,
    });
    assert.doesNotMatch(hidden, /<button[^>]*>导入海关回执<\/button>/);
    const purchase = withUser(
      purchasePages,
      createElement(WorkspaceFrame, {
        groups: menu,
        activeId: "invoice-followup",
        onNavigate() {},
        title: "开票跟进",
      }),
      scope,
    );
    for (const label of ["总体工作台", "应收开票看板", "开票跟进", "供应商档案", "NS 回写"])
      assert.ok(purchase.includes(label), label);
    assert.doesNotMatch(purchase, /海关报关单比对|财务核对|进项发票|发票比对|结汇对账|数据同步|人员与权限/);
  }
});
