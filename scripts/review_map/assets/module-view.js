(() => {
  const { data, detail, moduleSelect, el, grid, source, empty } = window.reviewMap;
  function showCode() {
    detail.append(
      el("h2", {}, "后端模块之间如何连接"),
      el(
        "p",
        {},
        "矩阵按源码静态导入生成：行模块读取列模块；数字是导入记录数。跨模块写入事件另见“事件订阅”。",
      ),
    );
    const evidence = el("div");
    const matrix = data.modules.map((owner) => [
      el("strong", {}, owner.code),
      ...data.modules.map((target) => {
        const refs = data.dependencies.filter((d) => d.from === owner.code && d.to === target.code);
        return refs.length
          ? el(
              "button",
              {
                "aria-label": `${owner.code} 导入 ${target.code}，${refs.length} 条证据`,
                onClick: () =>
                  evidence.replaceChildren(
                    el("h3", {}, `${owner.code} → ${target.code}`),
                    ...refs.map((d) =>
                      el(
                        "p",
                        {},
                        source(d.path, d.line),
                        " · ",
                        d.entry ? source(d.entry.path, d.entry.line, d.target) : el("code", {}, d.target),
                        d.public ? "（门面）" : "（私有导入，需修正）",
                      ),
                    ),
                  ),
              },
              refs.length,
            )
          : "—";
      }),
    ]);
    detail.append(
      grid(["读取方 ↓ / 被读取方 →", ...data.modules.map((m) => m.code)], matrix, "matrix"),
      evidence,
    );
    detail.append(
      el("h3", {}, "代码入口与分层"),
      el(
        "p",
        { class: "muted" },
        "按模块和层浏览实际文件；行数仅供定位，不作为拆分或质量评分。文件内容只在本地回环入口逐行展示。",
      ),
    );
    const input = el("input", {
      id: "code-search",
      type: "search",
      placeholder: "查文件名或分层，例如 dao、public.py",
    });
    const list = el("ul", { class: "file-list" });
    const showFiles = () => {
      const term = input.value.trim().toLocaleLowerCase();
      const files = data.files.filter(
        (file) =>
          (moduleSelect.value === "all" || file.module === moduleSelect.value) &&
          `${file.path} ${file.layer}`.toLocaleLowerCase().includes(term),
      );
      list.replaceChildren(
        ...(files.length
          ? files
              .slice(0, 150)
              .map((file) =>
                el(
                  "li",
                  {},
                  source(file.path, 1),
                  el("small", {}, `${file.module} / ${file.layer} · ${file.lines} 行`),
                ),
              )
          : [empty("没有匹配代码文件")]),
      );
      if (files.length > 150)
        list.append(
          el("li", { class: "muted" }, `当前显示前 150 / ${files.length} 个文件，请按模块或名称缩小范围。`),
        );
    };
    input.addEventListener("input", showFiles);
    detail.append(el("label", { for: "code-search" }, "查代码入口"), input, list);
    showFiles();
  }
  window.reviewMap.showCode = showCode;
})();
