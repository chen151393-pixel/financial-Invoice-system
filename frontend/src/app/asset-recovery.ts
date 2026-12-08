const RELOAD_KEY = "invoice:asset-recovery:last-reload";
const RELOAD_COOLDOWN = 5 * 60 * 1000;

type RecoveryWindow = Pick<Window, "sessionStorage" | "location" | "navigator">;

/** 只识别浏览器和 Vite 的资源下载错误，业务异常与模块执行异常不触发刷新。 */
export function isAssetLoadError(error: unknown): boolean {
  return (
    error instanceof Error &&
    /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS for/i.test(
      error.message,
    )
  );
}

/** 跨整页刷新保留冷却记录，避免持续缺文件、多实例版本不一致时循环刷新。 */
export function recoverAssetLoad(error: unknown, browser: RecoveryWindow = window): boolean {
  if (!isAssetLoadError(error) || !browser.navigator.onLine) return false;

  const now = Date.now();
  try {
    const previous = Number(browser.sessionStorage.getItem(RELOAD_KEY));
    if (previous > 0 && now - previous < RELOAD_COOLDOWN) return false;
    browser.sessionStorage.setItem(RELOAD_KEY, String(now));
  } catch {
    // 浏览器禁用存储时无法保证跨刷新限次，保留手动恢复入口。
    return false;
  }

  // reload 保留当前路径、查询和锚点；不重放业务写入请求。
  browser.location.reload();
  return true;
}
