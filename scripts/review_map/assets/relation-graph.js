(() => {
  const { tableByName, choose, el } = window.reviewMap;
  function relationGraph(table, relations) {
    const incoming = [
      ...new Set(relations.filter((r) => r.to === table.name && r.from !== table.name).map((r) => r.from)),
    ];
    const outgoing = [
      ...new Set(relations.filter((r) => r.from === table.name && r.to !== table.name).map((r) => r.to)),
    ];
    const height = Math.max(incoming.length, outgoing.length, 2) * 74 + 65;
    const centerX = incoming.length ? 340 : 5;
    const outgoingX = centerX + 335;
    const width = outgoing.length ? outgoingX + 265 : centerX + 265;
    const ns = "http://www.w3.org/2000/svg";
    function svgNode(tag, attrs, text) {
      const node = document.createElementNS(ns, tag);
      for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
      if (text) node.textContent = text;
      return node;
    }
    const svg = svgNode("svg", {
      viewBox: `0 0 ${width} ${height}`,
      width,
      height,
      role: "group",
      "aria-label": `${table.name} 的显式引用关系；完整字段关联见下表`,
    });
    const marker = svgNode("marker", {
      id: "arrow",
      markerWidth: "8",
      markerHeight: "8",
      refX: "7",
      refY: "3",
      orient: "auto",
    });
    marker.append(svgNode("path", { d: "M0,0 L0,6 L7,3 z", fill: "#667085" }));
    const defs = svgNode("defs", {});
    defs.append(marker);
    svg.append(defs);
    const center = (height - 50) / 2;
    const pos = (count, index) => (height - count * 74) / 2 + index * 74 + 15;
    for (const [names, fromLeft] of [
      [incoming, true],
      [outgoing, false],
    ]) {
      names.forEach((name, index) => {
        const y = pos(names.length, index) + 25;
        const physical = relations.some(
          (r) =>
            r.kind === "foreign_key" &&
            (fromLeft ? r.from === name && r.to === table.name : r.from === table.name && r.to === name),
        );
        svg.append(
          svgNode("path", {
            d: fromLeft
              ? `M265,${y} C300,${y} 310,${center + 25} ${centerX},${center + 25}`
              : `M${centerX + 260},${center + 25} C${centerX + 290},${center + 25} ${outgoingX - 35},${y} ${outgoingX},${y}`,
            class: `edge${physical ? "" : " logical"}`,
            "marker-end": "url(#arrow)",
          }),
        );
      });
    }
    function node(name, x, y, current = false) {
      const link = svgNode("a", {
        href: `#table=${encodeURIComponent(name)}`,
        class: current ? "current" : "",
        "aria-label": `${name} · ${tableByName.get(name)?.comment || "查看此表"}`,
      });
      link.addEventListener("click", (event) => {
        event.preventDefault();
        choose(name, "", true);
      });
      link.append(
        svgNode("title", {}, `${name}：${tableByName.get(name)?.comment || ""}`),
        svgNode("rect", { x, y, width: "260", height: "50", rx: "7" }),
      );
      const split = name.length > 31 ? name.lastIndexOf("_", 29) : -1;
      const lines = split > 0 ? [name.slice(0, split), name.slice(split + 1)] : [name];
      lines.forEach((text, index) =>
        link.append(svgNode("text", { x: x + 12, y: y + (lines.length === 1 ? 30 : 22) + index * 17 }, text)),
      );
      svg.append(link);
    }
    incoming.forEach((name, index) => node(name, 5, pos(incoming.length, index)));
    outgoing.forEach((name, index) => node(name, outgoingX, pos(outgoing.length, index)));
    node(table.name, centerX, center, true);
    if (incoming.length)
      svg.append(svgNode("text", { x: "5", y: "22", class: "graph-title" }, "其他表引用当前表"));
    if (outgoing.length)
      svg.append(svgNode("text", { x: outgoingX, y: "22", class: "graph-title" }, "当前表引用其他表"));
    const box = el(
      "div",
      { class: "relation-graph", tabindex: "0", "aria-label": "表引用关系图，可横向和纵向滚动" },
      svg,
    );
    requestAnimationFrame(() => {
      if (!box.isConnected) return;
      box.scrollLeft = Math.max(0, centerX + 130 - box.clientWidth / 2);
      box.scrollTop = Math.max(0, center + 25 - box.clientHeight / 2);
    });
    return box;
  }
  window.reviewMap.relationGraph = relationGraph;
})();
