(() => {
  const {
    data,
    detail,
    moduleSelect,
    search,
    state,
    tableByName,
    el,
    renderSidebar,
    matches,
    showTable,
    showCode,
    showEvents,
    showIssues,
    showDatabase,
    formatTime,
  } = window.reviewMap;
  function render() {
    document
      .querySelectorAll("[data-view]")
      .forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.view === state.view)));
    detail.replaceChildren();
    ({ tables: showTable, code: showCode, events: showEvents, issues: showIssues, database: showDatabase })[
      state.view
    ]();
  }
  window.reviewMap.render = render;

  for (const module of data.modules)
    moduleSelect.append(el("option", { value: module.code }, `${module.code} · ${module.label}`));
  const fields = data.tables.reduce((sum, table) => sum + table.fields.length, 0);
  const foreign = data.relations.filter((r) => r.kind === "foreign_key").length;
  document.getElementById("summary").textContent =
    `${data.modules.length} 个模块 / ${data.tables.length} 张实体表 / ${fields} 个字段 · ${foreign} 条物理外键 / ${data.relations.length - foreign} 条注释引用`;
  document.getElementById("snapshot-label").textContent =
    `生成于 ${formatTime(data.meta.generatedAt)} · ${data.meta.git.branch || "未知分支"} / ${(data.meta.git.head || "未读取 Git").slice(0, 8)} · ${data.meta.git.changes.length} 项相关未提交改动`;
  document.getElementById("snapshot-detail").append(
    el(
      "p",
      { class: "note warning" },
      `${data.meta.scope}。每次改代码后重新运行 review:map；review:verify 检查地图是否过期。`,
    ),
    el("p", {}, `迁移链最新：${data.meta.latestMigration}`),
    el("p", {}, "源码快照 SHA-256：", el("code", {}, data.meta.sourceFingerprint)),
    el(
      "ul",
      {},
      data.meta.git.changes.map((path) => el("li", {}, el("code", {}, path))),
    ),
  );
  document.querySelectorAll("[data-view]").forEach((button) =>
    button.addEventListener("click", () => {
      state.view = button.dataset.view;
      render();
    }),
  );
  function filterTables() {
    const rows = data.tables.filter(matches);
    if (!rows.some((table) => table.name === state.selected)) state.selected = rows[0]?.name || "";
    state.field = "";
    renderSidebar();
    render();
  }
  moduleSelect.addEventListener("change", filterTables);
  search.addEventListener("input", () => {
    state.view = "tables";
    filterTables();
  });
  const fragment = new URLSearchParams(location.hash.slice(1));
  if (tableByName.has(fragment.get("table"))) state.selected = fragment.get("table");
  state.field = fragment.get("field") || "";
  renderSidebar();
  render();
})();
