import assert from "node:assert/strict";
import { test } from "node:test";
import { isAssetLoadError, recoverAssetLoad } from "../src/app/asset-recovery.ts";

const missingChunk = new TypeError(
  "Failed to fetch dynamically imported module: https://example.invalid/assets/MatchingWorkspacePage-old.js",
);

function browserWith(storage = new Map()) {
  return {
    navigator: { onLine: true },
    sessionStorage: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
    },
    location: {
      href: "https://example.invalid/matching/123?tab=linked#item-2",
      reloads: 0,
      reload() {
        this.reloads += 1;
      },
    },
  };
}

test("识别 Chrome、Firefox、Safari 的分包失败与 Vite 的样式失败", () => {
  for (const message of [
    missingChunk.message,
    "error loading dynamically imported module: https://example.invalid/assets/page.js",
    "Importing a module script failed.",
    "Unable to preload CSS for /assets/page.css",
  ]) {
    assert.equal(isAssetLoadError(new TypeError(message)), true);
  }
  for (const error of [
    null,
    undefined,
    missingChunk.message,
    new Error("审批失败"),
    new SyntaxError("Unexpected token"),
  ]) {
    assert.equal(isAssetLoadError(error), false);
  }
});

test("旧分包失败自动刷新当前地址，刷新后重复失败不会形成循环", () => {
  const storage = new Map();
  const original = browserWith(storage);
  const href = original.location.href;
  assert.equal(recoverAssetLoad(missingChunk, original), true);
  assert.equal(original.location.reloads, 1);
  assert.equal(original.location.href, href);

  // 模拟浏览器已刷新：内存重新创建，同一标签页的 sessionStorage 仍在。
  const refreshed = browserWith(storage);
  assert.equal(recoverAssetLoad(missingChunk, refreshed), false);
  assert.equal(refreshed.location.reloads, 0);
  assert.equal(recoverAssetLoad(new Error("Unable to preload CSS for /assets/page.css"), refreshed), false);
});

test("冷却后允许恢复后续部署，但不在同一次失败中持续刷新", (t) => {
  const clock = t.mock.method(Date, "now", () => 1_000_000);
  const browser = browserWith();
  assert.equal(recoverAssetLoad(missingChunk, browser), true);
  clock.mock.mockImplementation(() => 1_000_000 + 5 * 60 * 1000 - 1);
  assert.equal(recoverAssetLoad(missingChunk, browser), false);
  clock.mock.mockImplementation(() => 1_000_000 + 5 * 60 * 1000);
  assert.equal(recoverAssetLoad(missingChunk, browser), true);
});

test("普通错误和离线失败保留提示，不自动刷新或消耗恢复机会", () => {
  const browser = browserWith();
  assert.equal(recoverAssetLoad(new Error("保存失败"), browser), false);
  browser.navigator.onLine = false;
  assert.equal(recoverAssetLoad(missingChunk, browser), false);
  assert.equal(browser.location.reloads, 0);
  browser.navigator.onLine = true;
  assert.equal(recoverAssetLoad(missingChunk, browser), true);
});

test("存储被禁用或写满时不冒险自动刷新", () => {
  for (const operation of ["getItem", "setItem"]) {
    const browser = browserWith();
    browser.sessionStorage[operation] = () => {
      throw new DOMException("Storage blocked", "SecurityError");
    };
    assert.equal(recoverAssetLoad(missingChunk, browser), false);
    assert.equal(browser.location.reloads, 0);
  }
});
