(() => {
  const { data, detail, moduleSelect, el, grid, empty, tableButton, tableByName, formatTime } =
    window.reviewMap;
  function showDatabase() {
    detail.append(el("h2", {}, "正式库结构与本地代码对照"));
    const snapshot = data.databaseSnapshot;
    if (!snapshot) {
      detail.append(
        empty(
          "尚未附加库结构快照。生成时使用 --schema-snapshot 指定只读导出的结构 JSON；本工具不自行连接数据库。",
        ),
      );
      return;
    }
    const meta = snapshot.meta;
    detail.append(
      el("p", {}, `${meta.label} · 导出于 ${formatTime(meta.capturedAt)} · MySQL ${meta.databaseVersion}`),
      el("p", {}, `正式快照迁移：${meta.schemaRevision}；本地迁移链：${data.meta.latestMigration}`),
      el(
        "p",
        { class: "note warning" },
        "这是导出时的结构，不是实时连接。只读元数据不含业务行；差异不等于缺陷，也不会自动生成迁移或删除旧表。默认值、完整约束与运行时兼容性仍须另行审查。",
      ),
    );
    const comparison = snapshot.comparison;
    const label = (name) => (tableByName.has(name) ? tableButton(name) : el("code", {}, name));
    detail.append(
      el("h3", {}, "表的存在范围"),
      grid(
        ["范围", "表"],
        [
          [
            "本地实体有、正式快照未见",
            comparison.onlyInCode.length ? comparison.onlyInCode.map(label) : "无",
          ],
          [
            "正式快照有、当前实体未声明",
            comparison.onlyInDatabase.length ? comparison.onlyInDatabase.map(label) : "无",
          ],
        ],
      ),
    );
    const changeKinds = {
      code_only: "本地有、快照未见",
      database_only: "快照有、本地未声明",
      type: "类型不同",
      collation: "有效排序规则不同",
      nullable: "可空性不同",
      comment: "字段备注不同",
    };
    const changes = el(
      "details",
      { class: "note" },
      el("summary", {}, `${comparison.fields.length} 项字段差异提示（已归一 MySQL 常见等价类型名称）`),
    );
    let changesBuilt = false;
    changes.addEventListener("toggle", () => {
      if (!changes.open || changesBuilt) return;
      changesBuilt = true;
      changes.append(
        grid(
          ["字段", "差异", "本地实体", "正式快照"],
          comparison.fields.map((change) => [
            tableButton(change.table, [change.field]),
            changeKinds[change.kind],
            el(
              "code",
              {},
              typeof change.code === "object" ? JSON.stringify(change.code) : String(change.code),
            ),
            el(
              "code",
              {},
              typeof change.database === "object" ? JSON.stringify(change.database) : String(change.database),
            ),
          ]),
          "relations",
        ),
      );
    });
    detail.append(changes, el("h3", {}, "正式快照中的全部表与字段"));
    const input = el("input", {
      id: "database-search",
      type: "search",
      placeholder: "搜索正式表、字段或中文备注",
    });
    const results = el("div");
    function showTables() {
      const query = input.value.trim().toLocaleLowerCase();
      const tables = snapshot.tables.filter(
        (table) =>
          (moduleSelect.value === "all" || table.name.startsWith(`${moduleSelect.value}_`)) &&
          (!query ||
            `${table.name} ${table.comment} ${table.fields.map((f) => `${f.name} ${f.comment}`).join(" ")}`
              .toLocaleLowerCase()
              .includes(query)),
      );
      results.replaceChildren(
        el(
          "p",
          { class: "muted" },
          `${tables.length} / ${snapshot.tables.length} 张快照表，展开后查看字段与物理约束`,
        ),
      );
      if (!tables.length) results.append(empty("没有匹配的正式快照结构，请调整筛选。"));
      for (const table of tables) {
        const section = el(
          "details",
          { class: "note" },
          el(
            "summary",
            {},
            el("code", {}, table.name),
            ` · ${table.comment || "未备注"} · ${table.fields.length} 字段`,
          ),
        );
        let built = false;
        section.addEventListener("toggle", () => {
          if (!section.open || built) return;
          built = true;
          section.append(
            el("p", {}, `实际主键：${table.primaryKey.join(" + ") || "未声明"}`),
            grid(
              ["实际字段", "类型", "可空", "正式备注"],
              table.fields.map((field) => [
                el("code", {}, field.name),
                field.type,
                field.nullable ? "可空" : "非空",
                field.comment || "未备注",
              ]),
              "fields",
            ),
          );
          if (table.foreignKeys.length)
            section.append(
              el("h3", {}, "实际物理外键"),
              grid(
                ["约束", "引用字段", "目标", "级联动作"],
                table.foreignKeys.map((fk) => [
                  fk.name,
                  fk.fields.join(" + "),
                  el("code", {}, `${fk.target} (${fk.targetFields.join(" + ")})`),
                  `ON DELETE：${fk.onDelete || "数据库默认"}；ON UPDATE：${fk.onUpdate || "数据库默认"}`,
                ]),
              ),
            );
          if (table.indexes.length)
            section.append(
              el("h3", {}, "实际索引"),
              grid(
                ["名称", "类别", "字段"],
                table.indexes.map((index) => [
                  index.name,
                  index.unique ? "唯一索引" : "普通索引",
                  index.fields.join(" + "),
                ]),
              ),
            );
        });
        results.append(section);
      }
    }
    input.addEventListener("input", showTables);
    detail.append(el("label", { for: "database-search" }, "正式结构筛选"), input, results);
    showTables();
  }
  window.reviewMap.showDatabase = showDatabase;
})();
