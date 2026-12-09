(() => {
  const { data, detail, moduleSelect, tableByName, el, grid, tableButton, empty } = window.reviewMap;
  function showIssues() {
    const issues = data.issues.filter(
      (item) =>
        moduleSelect.value === "all" ||
        item.table?.startsWith(`${moduleSelect.value}_`) ||
        item.from === moduleSelect.value,
    );
    detail.append(
      el("h2", {}, "结构审查清单"),
      el(
        "p",
        {},
        "错误会使 review:check 返回失败；待审查项提供证据，不自动修改字段、移除约束或补建数据库关系。",
      ),
    );
    if (issues.length)
      detail.append(
        grid(
          ["级别", "对象", "发现与证据"],
          issues.map((i) => [
            el(
              "span",
              { class: `badge ${i.severity === "error" ? "error" : "warning"}` },
              i.severity === "error" ? "错误" : "待审查",
            ),
            tableByName.has(i.table)
              ? tableButton(i.table, i.field ? [i.field] : [])
              : el("code", {}, i.path || i.table || "迁移链"),
            i.message,
          ]),
        ),
      );
    else
      detail.append(empty("本次静态结构检查未发现问题。这不等于业务正确性、实际库结构或扩展性能全部通过。"));
    detail.append(
      el("h3", {}, "只有迁移定义的保留表"),
      el(
        "p",
        { class: "muted" },
        "不在当前实体中，不因缺少代码引用而自动删除；是否存在于目标库须另行只读核实。",
      ),
      grid(
        ["表", "新建迁移", "后续修改"],
        data.migrationOnlyTables.map((t) => [
          el("code", {}, t.name),
          t.createdBy.join("、"),
          t.alteredBy.join("、") || "无",
        ]),
      ),
    );
  }
  window.reviewMap.showIssues = showIssues;
})();
