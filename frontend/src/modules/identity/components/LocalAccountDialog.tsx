import { useId, useRef, useState } from "react";
import { Alert, Button, Dialog, Field } from "../../../shared/components/ui";
import { createLocalAccount, resetLocalPassword } from "../api";
import type { AccessUser, RoleItem } from "../types";

export function LocalAccountDialog({
  user,
  roles,
  onClose,
}: {
  user?: AccessUser;
  roles: RoleItem[];
  onClose: (username?: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [role, setRole] = useState("");
  const [error, setError] = useState("");
  const usernameHint = useId();
  const submitting = useRef(false);
  async function submit(data: FormData) {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const credentials = {
        password: String(data.get("password") ?? ""),
        confirmation: String(data.get("confirmation") ?? ""),
      };
      const result = user
        ? await resetLocalPassword(user.id, { ...credentials, revision: user.resetRevision! })
        : await createLocalAccount({
            ...credentials,
            username: String(data.get("username") ?? "").trim(),
            name: String(data.get("name") ?? "").trim(),
            role,
            accessLines: data.getAll("lines").map(String),
          });
      onClose(result.username);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "操作结果待核实，请刷新列表");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  const close = () => onClose();
  return (
    <Dialog title={user ? "重置密码" : "新建账号"} busy={busy} onClose={close}>
      <form
        className="identity-local-account"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          void submit(new FormData(event.currentTarget));
        }}
      >
        {user ? (
          <Alert tone="warning">
            确认重置 {user.name}（{user.localUsername}
            ）的登录密码？当前密码和已登录会话将立即失效，角色与业务访问范围保持不变。
          </Alert>
        ) : (
          <>
            <Field label="用户名">
              <input
                name="username"
                required
                disabled={busy}
                placeholder="例如 ec.finance"
                aria-describedby={usernameHint}
              />
              <small className="identity-access-muted" id={usernameHint}>
                3–48 个字符，以英文字母开头。可用英文字母、数字、点、下划线和连字符。
              </small>
            </Field>
            <Field label="显示姓名">
              <input name="name" required disabled={busy} placeholder="例如 电商采购测试" />
            </Field>
            <Field label="初始角色">
              <select
                required
                disabled={busy}
                name="role"
                value={role}
                onChange={(e) => setRole(e.target.value)}
              >
                <option value="">请选择个人角色</option>
                {roles.map((item) => (
                  <option value={item.code} key={item.code}>
                    {item.label}
                  </option>
                ))}
              </select>
            </Field>
            {role === "admin" ? (
              <Alert tone="warning">系统管理员自动拥有两端全部权限，可管理其他账号。请确认授权对象。</Alert>
            ) : (
              <fieldset className="identity-local-lines">
                <legend>业务访问范围</legend>
                <label>
                  <input disabled={busy} type="checkbox" name="lines" value="ecommerce" />
                  电商端
                </label>
                <label>
                  <input disabled={busy} type="checkbox" name="lines" value="trade" />
                  外贸端
                </label>
              </fieldset>
            )}
            <p className="identity-access-muted">
              创建后账号即启用，可再设置多个角色。普通账号未勾选范围时无业务数据。财务获任一端授权后，可按页面权限使用跨端发票池。
            </p>
            <Alert tone="warning">本地账号与飞书账号使用同一业务库，审核、通知、回写等操作会真实生效。</Alert>
          </>
        )}
        <Field label={user ? "新密码" : "登录密码"}>
          <input name="password" type="password" autoComplete="new-password" required disabled={busy} />
        </Field>
        <Field label="确认密码">
          <input name="confirmation" type="password" autoComplete="new-password" required disabled={busy} />
        </Field>
        <p className="identity-access-muted">密码须为 12 至 128 个字符，可直接用于登录。</p>
        {error && <Alert tone="danger">{error}</Alert>}
        <div className="identity-role-dialog__actions">
          <Button disabled={busy} type="button" onClick={close}>
            取消
          </Button>
          <Button disabled={busy} variant="primary" type="submit">
            {busy ? "正在处理…" : user ? "确认重置" : "创建账号"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
