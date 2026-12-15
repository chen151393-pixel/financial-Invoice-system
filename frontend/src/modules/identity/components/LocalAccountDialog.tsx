import { useRef, useState } from "react";
import { Alert, Button, Dialog, Field } from "../../../shared/components/ui";
import { createLocalAccount, resetLocalPassword, type TemporaryCredential } from "../api";
import { formatTime } from "../format";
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
  const [credential, setCredential] = useState<TemporaryCredential>();
  const submitting = useRef(false);
  async function submit(data: FormData) {
    if (submitting.current || credential) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const result = user
        ? await resetLocalPassword(user.id, user.resetRevision!)
        : await createLocalAccount({
            username: String(data.get("username") ?? "").trim(),
            name: String(data.get("name") ?? "").trim(),
            role,
            accessLines: data.getAll("lines").map(String),
          });
      setCredential(result);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "操作结果待核实，请刷新列表");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  const close = () => onClose(credential?.username);
  return (
    <Dialog
      title={credential ? "临时密码已生成" : user ? "重置密码" : "新建账号"}
      busy={busy}
      onClose={close}
    >
      {credential ? (
        <div className="identity-local-account">
          <Alert tone="warning">
            临时密码仅在此处显示一次，至 {formatTime(credential.expiresAt)} 有效。请通过安全渠道交给本人。
          </Alert>
          <Field label="用户名">
            <input readOnly value={credential.username} onFocus={(e) => e.target.select()} />
          </Field>
          <Field label="临时密码">
            <input
              readOnly
              autoComplete="off"
              value={credential.temporaryPassword}
              onFocus={(e) => e.target.select()}
            />
          </Field>
          <p className="identity-access-muted">
            登录时选择“首次登录或修改密码”，输入临时密码，再设置个人密码。使用不同浏览器配置文件可同时测试多个账号。
          </p>
          <div className="identity-role-dialog__actions">
            <Button variant="primary" onClick={close}>
              已保存，查看账号
            </Button>
          </div>
        </div>
      ) : (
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
                  placeholder="3–48 位，字母开头，可含数字和 . _ -"
                />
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
              <Alert tone="warning">
                本地账号与飞书账号使用同一业务库，审核、通知、回写等操作会真实生效。
              </Alert>
            </>
          )}
          {error && <Alert tone="danger">{error}</Alert>}
          <div className="identity-role-dialog__actions">
            <Button disabled={busy} type="button" onClick={close}>
              取消
            </Button>
            <Button disabled={busy} variant="primary" type="submit">
              {busy ? "正在处理…" : user ? "确认重置" : "创建并生成临时密码"}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
