(() => {
  const {
    data,
    state,
    detail,
    tableByName,
    moduleLabels,
    source,
    el,
    grid,
    empty,
    tableButton,
    relationGraph,
  } = window.reviewMap;
  function fieldTable(table, term = "") {
    const query = term.trim().toLocaleLowerCase();
    const fields = table.fields.filter(
      (field) => !query || `${field.name} ${field.comment} ${field.type}`.toLocaleLowerCase().includes(query),
    );
    if (!fields.length) return empty("此表没有匹配字段，请修改字段关键词。");
    const rows = fields.map((field) => {
      const references = data.relations.filter((r) => r.from === table.name && r.fields.includes(field.name));
      const flags = [
        field.primary ? "主键" : null,
        field.nullable ? "可空" : "非空",
        field.computed ? "生成列" : null,
      ]
        .filter(Boolean)
        .join(" · ");
      const notes = el("div", {}, field.comment || el("strong", {}, "缺少字段说明"));
      if (field.default !== null)
        notes.append(el("div", { class: "muted" }, "数据库默认：", el("code", {}, field.default)));
      if (field.collation)
        notes.append(el("div", { class: "muted" }, `有效排序规则：${field.collation}（字段声明或表默认）`));
      if (field.computed !== null)
        notes.append(el("div", { class: "muted" }, "生成表达式：", el("code", {}, field.computed)));
      for (const reference of references)
        notes.append(
          el(
            "div",
            {},
            el("span", { class: "badge" }, reference.kind === "foreign_key" ? "物理外键" : "注释引用"),
            " → ",
            tableButton(reference.to, reference.targetFields),
          ),
        );
      const row = el(
        "tr",
        { id: `field-${field.name}`, class: state.field === field.name ? "field-focus" : "" },
        el("td", {}, el("code", {}, field.name)),
        el("td", {}, el("code", {}, field.type)),
        el("td", {}, flags),
        el("td", {}, notes),
        el(
          "td",
          {},
          source(
            table.definition.path,
            field.line,
            field.directDefinition ? `第 ${field.line} 行` : "实体入口／公共字段",
          ),
        ),
      );
      return row;
    });
    return el(
      "div",
      { class: "scroll", role: "region", "aria-label": "字段结构，可横向滚动", tabindex: "0" },
      el(
        "table",
        { class: "fields" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            ["字段", "MySQL 类型", "约束", "含义、默认与引用", "源码"].map((text) =>
              el("th", { scope: "col" }, text),
            ),
          ),
        ),
        el("tbody", {}, rows),
      ),
    );
  }

  function showTable() {
    const table = tableByName.get(state.selected);
    if (!table) {
      detail.append(empty("没有匹配表，清除或调整左侧筛选后继续审查。"));
      return;
    }
    detail.append(
      el("h2", {}, table.name),
      el("p", {}, table.comment),
      el(
        "div",
        { class: "metadata" },
        `归属：${table.module} · ${moduleLabels.get(table.module)}`,
        `字段：${table.fields.length}`,
        source(table.definition.path, table.definition.line),
      ),
      el("p", { class: "muted" }, "结构以当前实体声明为准；字段备注不替代业务校验或账套、版本等关联条件。"),
    );
    const nearby = data.relations.filter(
      (r) =>
        (r.from === table.name || r.to === table.name) &&
        (state.relationKind === "all" || r.kind === state.relationKind),
    );
    const select = el(
      "select",
      { id: "relation-kind" },
      ...[
        ["all", "全部显式关系"],
        ["foreign_key", "仅物理外键"],
        ["comment_reference", "仅注释声明"],
      ].map(([value, text]) => el("option", { value }, text)),
    );
    select.value = state.relationKind;
    select.addEventListener("change", () => {
      state.relationKind = select.value;
      window.reviewMap.render();
      document.getElementById("relation-kind")?.focus();
    });
    detail.append(
      el("h3", {}, "表之间如何关联"),
      el(
        "div",
        { class: "relation-controls" },
        el("label", { for: "relation-kind" }, "关系来源"),
        select,
        "实线：包含物理外键；虚线：仅注释声明。箭头指向被引用表，自关联见列表。",
      ),
    );
    if (nearby.length)
      detail.append(
        relationGraph(table, nearby),
        grid(
          ["引用字段", "目标字段", "证据", "定位"],
          nearby.map((r) => [
            tableButton(r.from, r.fields),
            tableButton(r.to, r.targetFields),
            el(
              "div",
              {},
              el("span", { class: "badge" }, r.kind === "foreign_key" ? "物理外键" : "注释声明的逻辑引用"),
              el("p", {}, r.evidence),
              r.kind === "foreign_key"
                ? el(
                    "p",
                    { class: "muted" },
                    `ON DELETE：${r.onDelete || "数据库默认"}；ON UPDATE：${r.onUpdate || "数据库默认"}`,
                  )
                : null,
            ),
            source(r.path, r.line),
          ]),
          "relations",
        ),
      );
    else detail.append(empty("此范围内没有显式关联；不会根据字段名称自动猜测外键。"));
    detail.append(el("h3", {}, "字段、类型与业务含义"));
    const fieldSearch = el("input", {
      id: "field-search",
      type: "search",
      placeholder: "在当前表中查字段，例如 status、金额",
    });
    const fields = el("div", {}, fieldTable(table));
    fieldSearch.addEventListener("input", () => fields.replaceChildren(fieldTable(table, fieldSearch.value)));
    detail.append(el("label", { for: "field-search" }, "当前表字段筛选"), fieldSearch, fields);
    const unresolved = table.fields.filter(
      (f) =>
        !f.primary &&
        /_ids?$/.test(f.name) &&
        !data.relations.some((r) => r.from === table.name && r.fields.includes(f.name)),
    );
    if (unresolved.length)
      detail.append(
        el(
          "details",
          { class: "note" },
          el(
            "summary",
            {},
            `${unresolved.length} 个 ID 样式字段未声明显式关联（可能是外部标识，不等于缺陷）`,
          ),
          el(
            "ul",
            {},
            unresolved.map((f) => el("li", {}, el("code", {}, f.name), "：", f.comment)),
          ),
        ),
      );
    detail.append(
      el("h3", {}, "索引与约束"),
      grid(
        ["类别", "名称", "字段／表达式"],
        [
          ...(table.primaryKey.length
            ? [["主键", "PRIMARY", el("code", {}, table.primaryKey.join(" + "))]]
            : []),
          ...table.indexes.map((i) => [
            i.unique ? "唯一索引" : "普通索引",
            i.name,
            el("code", {}, i.fields.join(" + ")),
          ]),
          ...table.unique.map((i) => ["唯一约束", i.name || "未命名", el("code", {}, i.fields.join(" + "))]),
          ...table.checks.map((c) => ["检查约束", c.name || "未命名", el("code", {}, c.sql)]),
        ],
      ),
    );
    detail.append(
      el("h3", {}, "迁移与人工说明"),
      el(
        "p",
        {},
        "新建：",
        table.createdBy.map((id) => source(`backend/migrations/versions/${id}.py`, 1, id)),
      ),
      el(
        "p",
        {},
        "后续修改：",
        table.alteredBy.length
          ? table.alteredBy.map((id) => source(`backend/migrations/versions/${id}.py`, 1, `${id} `))
          : "无",
      ),
      el("p", {}, source("docs/mysql/current-data-dictionary.md", null, "打开人工字段字典（补充业务口径）")),
    );
    detail.append(
      el("h3", {}, "静态代码引用"),
      el(
        "p",
        { class: "muted" },
        "直接实体符号及 .c.字段 的静态位置；动态 SQL、别名与间接门面不保证全部捕获，不作为完整运行时读写链。",
      ),
    );
    const uses = new Map();
    for (const use of table.uses) {
      const key = `${use.path}:${use.line}`;
      if (!uses.has(key)) uses.set(key, { ...use, fields: new Set() });
      if (use.field) uses.get(key).fields.add(use.field);
    }
    const records = [...uses.values()];
    const box = el("ul", { class: "file-list" });
    const more = el("button", { onClick: () => appendUses() }, "继续显示引用位置");
    let count = 0;
    function appendUses() {
      const next = Math.min(count + 50, records.length);
      for (const use of records.slice(count, next))
        box.append(
          el(
            "li",
            {},
            source(use.path, use.line),
            el("small", {}, [...use.fields].join("、") || "表符号引用"),
          ),
        );
      count = next;
      more.hidden = count >= records.length;
    }
    appendUses();
    detail.append(
      records.length
        ? el("div", {}, el("p", {}, `${records.length} 个静态引用位置`), box, more)
        : empty("未捕获直接引用；需结合模块门面和动态调用人工确认。"),
    );
  }
  window.reviewMap.showTable = showTable;
})();
