(() => {
  const { data, detail, moduleSelect, el, grid, source, empty } = window.reviewMap;
  function showEvents() {
    const events = data.events.filter(
      (event) =>
        moduleSelect.value === "all" ||
        `${event.event} ${event.handler}`.includes(`.modules.${moduleSelect.value}.`),
    );
    detail.append(
      el("h2", {}, "事件订阅与注册顺序"),
      el(
        "p",
        {},
        "来自 app.py 的显式 events.subscribe。箭头表示登记的事件处理方向，不表示外部系统调用或已执行成功；同一事件按源码注册顺序处理。",
      ),
      grid(
        ["源码位置", "事件 → 处理函数"],
        events.map((event) => [
          source(event.path, event.line, `app.py:${event.line}`),
          el(
            "div",
            { class: "event-path" },
            event.eventEntry
              ? source(event.eventEntry.path, event.eventEntry.line, event.event)
              : el("code", {}, event.event),
            "→",
            event.handlerEntry
              ? source(event.handlerEntry.path, event.handlerEntry.line, event.handler)
              : el("code", {}, event.handler),
          ),
        ]),
      ),
    );
    if (!events.length) detail.append(empty("当前模块没有捕获到显式订阅，请检查筛选及装配源码。"));
  }
  window.reviewMap.showEvents = showEvents;
})();
