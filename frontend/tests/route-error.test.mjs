import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, PageLoadFailure;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.ts", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
    logLevel: "error",
  });
  ({ PageLoadFailure } = await server.ssrLoadModule("/src/app/RouteErrorPage.tsx"));
});
after(async () => {
  await server?.close();
});

test("资源失败复用统一组件并提供中文恢复入口，不显示地址和堆栈", () => {
  const html = renderToStaticMarkup(
    createElement(PageLoadFailure, {
      error: new TypeError(
        "Failed to fetch dynamically imported module: https://private.invalid/assets/old.js",
      ),
    }),
  );
  assert.match(html, /页面资源加载失败/);
  assert.match(html, /检查网络后刷新页面/);
  assert.match(html, /role="alert"/);
  assert.match(html, /<button[^>]*>刷新页面<\/button>/);
  assert.doesNotMatch(html, /private\.invalid|old\.js|TypeError|Unexpected Application Error/);
});

test("普通页面异常使用通用提示，不误报为系统更新", () => {
  const html = renderToStaticMarkup(createElement(PageLoadFailure, { error: new Error("private details") }));
  assert.match(html, /页面暂时无法打开/);
  assert.doesNotMatch(html, /系统可能已更新|private details/);
});
