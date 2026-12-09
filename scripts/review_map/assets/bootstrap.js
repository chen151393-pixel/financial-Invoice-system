(() => {
  function showFailure() {
    const target = document.querySelector("#detail");
    if (!target) return;
    const message = document.createElement("p");
    message.className = "note error";
    message.setAttribute("role", "alert");
    message.textContent =
      "审查地图未能完成加载。请运行 review:check 检查源码，再重新运行 review:map 生成快照；不要据不完整页面判断结构。";
    target.replaceChildren(message);
  }
  window.addEventListener("error", showFailure);
  window.addEventListener("unhandledrejection", showFailure);
})();
