import assert from "node:assert/strict";
import test from "node:test";
import {
  http,
  httpFile,
  HttpError,
  onForbidden,
  onUnauthorized,
  setWorkspaceLine,
} from "../src/shared/api/http.ts";

test("合同下载保留二进制和中文文件名，过期响应复用后端错误", async (t) => {
  const filename = "1836_供应商.xlsx";
  const bytes = new Uint8Array([80, 75, 255, 0]);
  const fetchMock = t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(bytes, {
        headers: { "Content-Disposition": "attachment; filename*=UTF-8''" + encodeURIComponent(filename) },
      }),
  );
  const read = () => httpFile("/task/1/contracts/1/download", {}, new AbortController().signal);
  const result = await read();
  assert.equal(result.filename, filename);
  assert.deepEqual(new Uint8Array(await result.blob.arrayBuffer()), bytes);
  fetchMock.mock.mockImplementation(async () => Response.json({ error: "请重新预览" }, { status: 409 }));
  await assert.rejects(read(), /请重新预览/);
  fetchMock.mock.mockImplementation(async () => new Response("<html>proxy</html>"));
  await assert.rejects(read(), /缺少文件名/);
});

test("明确的业务拒绝保留HTTP状态供表单恢复", async (t) => {
  t.mock.method(globalThis, "fetch", async () =>
    Response.json({ error: "请填写人工确认说明" }, { status: 422 }),
  );
  await assert.rejects(http("/matching/invoices/1/links", "POST", {}), (error) => {
    assert.ok(error instanceof HttpError);
    assert.equal(error.status, 422);
    assert.equal(error.message, "请填写人工确认说明");
    return true;
  });
});

test("表单保留后端字段错误，忽略非文本或异常结构", async (t) => {
  const mock = t.mock.method(globalThis, "fetch", async () =>
    Response.json(
      {
        error: "请检查金额",
        fieldErrors: {
          receivedAmount: "到账金额最多两位小数",
          note: null,
          payer: { input: "private" },
          empty: "",
        },
      },
      { status: 400 },
    ),
  );
  await assert.rejects(http("/settlement/batches", "POST", {}), (error) => {
    assert.ok(error instanceof HttpError);
    assert.deepEqual(error.fieldErrors, { receivedAmount: "到账金额最多两位小数" });
    assert.equal(error.status, 400);
    return true;
  });
  for (const fieldErrors of [null, "private", ["private"]]) {
    mock.mock.mockImplementation(async () => Response.json({ error: "失败", fieldErrors }, { status: 400 }));
    await assert.rejects(http("/settlement/batches", "POST", {}), (error) => {
      assert.deepEqual(error.fieldErrors, {});
      return true;
    });
  }
});

test("公共请求正确处理代理和后端响应", async (t) => {
  const cases = [
    [500, "", /后端服务暂时不可用（HTTP 500）/],
    [502, "<html>private-proxy-error</html>", /HTTP 502/],
    [503, '{"error":"NS 配置不完整"}', /NS 配置不完整/],
    [401, '{"error":"请先登录"}', /请先登录/],
    [404, "", /HTTP 404/],
    [500, '{"error":""}', /HTTP 500/],
    [200, "", /数据为空或格式异常/],
    [200, "<html>private-page</html>", /数据为空或格式异常/],
    [200, "null", /数据为空或格式异常/],
  ];
  for (const [status, body, expected] of cases) {
    await t.test(`${status} ${body}`, async (t) => {
      let calls = 0;
      t.mock.method(globalThis, "fetch", async () => {
        calls += 1;
        return new Response(body, { status });
      });
      await assert.rejects(http("/session/local", "POST", {}), (error) => {
        assert.match(error.message, expected);
        assert.doesNotMatch(error.message, /private-|Unexpected|JSON input/);
        return true;
      });
      assert.equal(calls, 1);
    });
  }
});

test("正常响应保留数据与请求参数", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "/api/session/local");
    assert.equal(options.method, "POST");
    assert.equal(options.credentials, "same-origin");
    assert.equal(options.body, "{}");
    return Response.json({ authenticated: true });
  });
  assert.deepEqual(await http("/session/local", "POST", {}), { authenticated: true });
});

test("网络错误显示中文，取消请求保留原异常", async (t) => {
  const mock = t.mock.method(globalThis, "fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  await assert.rejects(http("/session/local"), /无法连接服务或连接已中断/);
  const aborted = new DOMException("cancelled", "AbortError");
  mock.mock.mockImplementation(async () => {
    throw aborted;
  });
  await assert.rejects(http("/session/local"), (error) => error === aborted);
});

test("读取响应时断线也显示中文", async (t) => {
  t.mock.method(globalThis, "fetch", async () => ({
    text: async () => {
      throw new TypeError("terminated");
    },
  }));
  await assert.rejects(http("/session/local"), /无法连接服务或连接已中断/);
});

test("会话失效通知可取消订阅，403和网络失败不触发重新登录", async (t) => {
  let notified = 0;
  const unsubscribe = onUnauthorized(() => {
    notified += 1;
  });
  const mock = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ error: "请先登录" }, { status: 401 }),
  );
  try {
    await assert.rejects(http("/invoices"), /请先登录/);
    assert.equal(notified, 1);
    mock.mock.mockImplementation(async () => Response.json({ error: "请求来源不匹配" }, { status: 403 }));
    await assert.rejects(http("/invoices"), /请求来源不匹配/);
    assert.equal(notified, 1);
    mock.mock.mockImplementation(async () => {
      throw new TypeError("network");
    });
    await assert.rejects(http("/invoices"), /无法连接/);
    assert.equal(notified, 1);
    unsubscribe();
    mock.mock.mockImplementation(async () => Response.json({ error: "请先登录" }, { status: 401 }));
    await assert.rejects(http("/invoices"), /请先登录/);
    assert.equal(notified, 1);
  } finally {
    unsubscribe();
  }
});

test("403 可刷新页面权限但不自动重放业务请求，监听可取消", async (t) => {
  let notified = 0,
    calls = 0;
  const unsubscribe = onForbidden(() => {
    notified++;
  });
  t.mock.method(globalThis, "fetch", async () => {
    calls++;
    return Response.json({ error: "没有页面权限" }, { status: 403 });
  });
  try {
    await assert.rejects(http("/review/declarations/query", "POST", {}), /没有页面权限/);
    assert.equal(calls, 1);
    assert.equal(notified, 1);
    unsubscribe();
    await assert.rejects(http("/invoices"));
    assert.equal(notified, 1);
  } finally {
    unsubscribe();
  }
});

test("按请求固定当前业务端，切换后不复用另一端响应缓存", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (_, init) => {
    calls.push([init.headers["X-Business-Line"], init.cache]);
    return Response.json({});
  });
  try {
    setWorkspaceLine("trade");
    await http("/task/board/query", "POST", {});
    setWorkspaceLine("ecommerce");
    await http("/tasks/1");
    assert.deepEqual(calls, [
      ["trade", "no-store"],
      ["ecommerce", "no-store"],
    ]);
  } finally {
    setWorkspaceLine(undefined);
  }
});

test("标签页绑定登录时的会话，主动退出后清除", async (t) => {
  const seen = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    seen.push(init.headers["X-Session-Context"]);
    return Response.json({}, { headers: { "X-Session-Context": "test-tab" } });
  });
  await http("/session");
  await http("/identity/users");
  await http("/session", "DELETE");
  await http("/session/options");
  assert.deepEqual(seen, [undefined, "test-tab", "test-tab", undefined]);
});
