import { useCallback, useEffect, useState } from "react";
import { useBeforeUnload, useBlocker } from "react-router";
import { paths } from "../../../app/paths";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Dialog,
  EmptyState,
  ErrorState,
  Icon,
  Skeleton,
} from "../../../shared/components/ui";
import { AccessTabs } from "../components/AccessTabs";
import { RolePageForm } from "../components/RolePageForm";
import { useRolePages } from "../hooks/useRolePages";
import "./access.css";
import "./role-pages.css";

export function RolePagesPage() {
  const { data, error, loading, reload: readAgain, save, generation } = useRolePages();
  const [selected, setSelected] = useState("purchaser");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [pending, setPending] = useState<{ code: string } | "reload" | null>(null);
  const role = data?.roles.find((item) => item.code === selected) ?? data?.roles[0];
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      (dirty || busy) &&
      currentLocation.pathname !== nextLocation.pathname &&
      nextLocation.pathname !== paths.login,
  );
  useBeforeUnload(
    useCallback(
      (event) => {
        if (dirty || busy) {
          event.preventDefault();
          event.returnValue = "";
        }
      },
      [dirty, busy],
    ),
  );
  useEffect(() => {
    // 保存成功后继续原本的离开操作；失败时保留勾选，仍需明确放弃。
    if (blocker.state === "blocked" && !dirty && !busy) blocker.proceed();
  }, [blocker, dirty, busy]);
  async function reload() {
    if (dirty) setPending("reload");
    else await readAgain();
  }
  function stay() {
    setPending(null);
    if (blocker.state === "blocked") blocker.reset();
  }
  function discard() {
    if (busy) return;
    if (blocker.state === "blocked") {
      setPending(null);
      blocker.proceed();
    } else {
      // 重新读取失败时保留原勾选及脏状态；成功后由新表单接替。
      if (pending === "reload") void readAgain();
      else if (pending) {
        setDirty(false);
        setSelected(pending.code);
      }
      setPending(null);
    }
  }
  return (
    <div className="identity-access-page identity-permissions">
      <AccessTabs value="roles" />
      {error && (
        <ErrorState
          title="角色权限读取失败"
          message={error}
          action={
            <Button disabled={busy} onClick={() => void reload()}>
              重新读取
            </Button>
          }
        />
      )}
      {!data ? (
        loading && <Skeleton rows={6} label="正在读取角色页面权限" />
      ) : (
        <div className="identity-role-layout" aria-busy={loading}>
          <Card>
            <CardHeader title="角色列表" />
            <CardContent className="identity-role-list">
              {data.roles.map((item) => (
                <Button
                  key={item.code}
                  disabled={busy || loading}
                  aria-pressed={role?.code === item.code}
                  onClick={() => {
                    if (item.code === role?.code) return;
                    if (dirty) setPending({ code: item.code });
                    else setSelected(item.code);
                  }}
                >
                  <Icon name="users" />
                  <span>{item.label}</span>
                  {!item.editable && <Badge>内置</Badge>}
                </Button>
              ))}
              <p className="identity-access-muted">选择角色后配置页面权限</p>
            </CardContent>
          </Card>
          {role ? (
            <RolePageForm
              key={`${role.code}:${generation}`}
              role={role}
              pages={data.pages}
              onSave={save}
              onReload={reload}
              onBusy={setBusy}
              onDirty={setDirty}
            />
          ) : (
            <EmptyState title="暂无可配置角色" />
          )}
        </div>
      )}
      {(pending || blocker.state === "blocked") && (
        <Dialog title={busy ? "正在保存页面权限" : "放弃未保存的权限修改？"} onClose={stay} busy={busy}>
          <p>
            {busy
              ? "请等待保存结果后再离开，避免误判权限是否已生效。"
              : "当前勾选尚未保存。放弃后将丢失本次修改，已生效的权限不会改变。"}
          </p>
          <div className="identity-access-actions">
            <Button disabled={busy} onClick={stay}>
              继续编辑
            </Button>
            <Button disabled={busy} onClick={discard}>
              放弃修改并继续
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
