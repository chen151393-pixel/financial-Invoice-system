(() => {
  const data = JSON.parse(document.getElementById("review-data").textContent);
  const tableByName = new Map(data.tables.map((table) => [table.name, table]));
  const moduleLabels = new Map(data.modules.map((module) => [module.code, module.label]));
  const detail = document.getElementById("detail");
  const search = document.getElementById("search");
  const moduleSelect = document.getElementById("module");
  const state = { view: "tables", selected: "matching_allocations", relationKind: "all", field: "" };
  function el(tag, attributes = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attributes)) {
      if (key === "onClick") node.addEventListener("click", value);
      else node.setAttribute(key, value);
    }
    for (const child of children.flat(Infinity)) {
      if (child !== undefined && child !== null)
        node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function source(path, line, label) {
    if (!path) return el("span", { class: "muted" }, "未定位");
    const text = label || `${path}${line ? `:${line}` : ""}`;
    if (location.protocol === "file:")
      return el("code", { title: "本地文件模式：复制源码路径到编辑器；--serve 可打开逐行源码" }, text);
    return el(
      "a",
      {
        href: `/source?path=${encodeURIComponent(path)}${line ? `#L${line}` : ""}`,
        target: "_blank",
        rel: "noreferrer",
      },
      text,
    );
  }

  function grid(headers, rows, className = "") {
    const table = el(
      "table",
      { class: className },
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          headers.map((h) => el("th", { scope: "col" }, h)),
        ),
      ),
      el(
        "tbody",
        {},
        rows.map((row) =>
          el(
            "tr",
            {},
            row.map((cell) => el("td", {}, cell)),
          ),
        ),
      ),
    );
    return el(
      "div",
      { class: "scroll", role: "region", "aria-label": `${headers.join("、")}，可横向滚动`, tabindex: "0" },
      table,
    );
  }

  function empty(message) {
    return el("p", { class: "empty" }, message);
  }
  function formatTime(value) {
    return new Date(value).toLocaleString("zh-CN", {
      hour12: false,
      timeZone: "Asia/Shanghai",
      timeZoneName: "short",
    });
  }

  function tableButton(name, fields = []) {
    return el(
      "button",
      { onClick: () => choose(name, fields[0], true) },
      el("code", {}, name),
      fields.length ? ` · ${fields.join(" + ")}` : "",
    );
  }

  function matches(table) {
    const query = search.value.trim().toLocaleLowerCase();
    return (
      (moduleSelect.value === "all" || table.module === moduleSelect.value) &&
      (!query ||
        [table.name, table.comment, ...table.fields.flatMap((field) => [field.name, field.comment])]
          .join(" ")
          .toLocaleLowerCase()
          .includes(query))
    );
  }

  function choose(name, field = "", jump = false) {
    if (!tableByName.has(name)) return;
    state.selected = name;
    state.field = field;
    state.view = "tables";
    if (jump) {
      moduleSelect.value = "all";
      search.value = "";
    }
    history.replaceState(
      null,
      "",
      `#table=${encodeURIComponent(name)}${field ? `&field=${encodeURIComponent(field)}` : ""}`,
    );
    renderSidebar();
    window.reviewMap.render();
    detail.focus({ preventScroll: true });
    if (field)
      requestAnimationFrame(() =>
        document.getElementById(`field-${field}`)?.scrollIntoView({ block: "center" }),
      );
  }

  function renderSidebar() {
    const rows = data.tables.filter(matches);
    document.getElementById("result-count").textContent = `${rows.length} / ${data.tables.length} 张实体表`;
    document
      .getElementById("tables")
      .replaceChildren(
        ...(rows.length
          ? rows.map((table) =>
              el(
                "button",
                { "aria-pressed": String(table.name === state.selected), onClick: () => choose(table.name) },
                el("code", {}, table.name),
                el("small", {}, table.comment || "缺少表说明"),
              ),
            )
          : [empty("没有匹配表，请调整筛选。无需访问数据库。")]),
      );
  }
  window.reviewMap = {
    data,
    tableByName,
    moduleLabels,
    detail,
    search,
    moduleSelect,
    state,
    el,
    source,
    grid,
    empty,
    tableButton,
    matches,
    choose,
    renderSidebar,
    formatTime,
  };
})();
