/** 同域请求与错误解析，业务模块不自行创建第二套请求客户端。 */
let sessionContext: string | null = null;
let selected: "trade" | "ecommerce" | undefined;

export function setWorkspaceLine(line: typeof selected) {
  selected = line;
}

export function workspaceLine() {
  return selected;
}

const unauthorizedListeners = new Set<() => void>();
const forbiddenListeners = new Set<() => void>();

/** 403 只触发权限重新读取，不重新登录或自动重放原业务请求。 */
export function onForbidden(listener: () => void) {
  forbiddenListeners.add(listener);
  return () => {
    forbiddenListeners.delete(listener);
  };
}

export function onUnauthorized(listener: () => void) {
  unauthorizedListeners.add(listener);
  return () => {
    unauthorizedListeners.delete(listener);
  };
}

export class HttpError extends Error {
  readonly status: number;
  readonly fieldErrors: Readonly<Record<string, string>>;

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.name = "HttpError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

export async function http<T>(
  path: string,
  method = "GET",
  value?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  return (await request(path, method, value, signal, false)) as T;
}

export async function httpFile(path: string, value: unknown, signal: AbortSignal) {
  const result = await request(path, "POST", value, signal, true);
  if (!(result instanceof Response)) throw new Error("下载响应无效，请重新下载");
  const disposition = result.headers.get("Content-Disposition") ?? "";
  const filename = /filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];
  if (!filename) throw new Error("下载响应缺少文件名，请重新下载");
  const blob = await result.blob();
  if (!blob.size) throw new Error("下载文件为空，请重新下载");
  return { filename: decodeURIComponent(filename), blob };
}

async function request(
  path: string,
  method: string,
  value: unknown,
  signal: AbortSignal | undefined,
  file: boolean,
): Promise<unknown> {
  const expected = sessionContext;
  let response: Response;
  let text: string;
  try {
    response = await fetch(`/api${path}`, {
      method,
      signal,
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        ...(value !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(expected ? { "X-Session-Context": expected } : {}),
        ...(selected ? { "X-Business-Line": selected } : {}),
      },
      ...(value !== undefined ? { body: JSON.stringify(value) } : {}),
    });
    if (response.ok && path === "/session") {
      if (method === "GET" && expected === sessionContext)
        sessionContext = response.headers.get("X-Session-Context");
      if (method === "DELETE" || method === "POST") sessionContext = null;
    }
    if (response.ok && file) return response;
    text = await response.text();
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    if (error instanceof TypeError) {
      throw new Error("无法连接服务或连接已中断，请检查网络及后端服务是否启动");
    }
    throw error;
  }
  if (response.status === 401) unauthorizedListeners.forEach((listener) => listener());
  if (response.status === 403) forbiddenListeners.forEach((listener) => listener());
  const fallback = response.ok
    ? "服务返回的数据为空或格式异常，请联系管理员检查接口响应"
    : response.status >= 500
      ? `后端服务暂时不可用（HTTP ${response.status}），请确认后端已启动或联系管理员检查服务日志`
      : `请求失败（HTTP ${response.status}），请重新加载页面或联系管理员`;
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch (error) {
    // 代理可能返回空正文或 HTML，不能让解析错误掩盖 HTTP 失败，也不回显原始正文。
    if (error instanceof SyntaxError) throw new Error(fallback);
    throw error;
  }
  if (!response.ok) {
    const message =
      typeof data === "object" &&
      data !== null &&
      "error" in data &&
      typeof data.error === "string" &&
      data.error.trim()
        ? data.error
        : fallback;
    const fieldErrors =
      typeof data === "object" &&
      data !== null &&
      "fieldErrors" in data &&
      typeof data.fieldErrors === "object" &&
      data.fieldErrors !== null &&
      !Array.isArray(data.fieldErrors)
        ? Object.fromEntries(
            Object.entries(data.fieldErrors).filter(
              (entry): entry is [string, string] => typeof entry[1] === "string" && !!entry[1].trim(),
            ),
          )
        : {};
    throw new HttpError(message, response.status, fieldErrors);
  }
  if (data === null) throw new Error(fallback);
  return data;
}
