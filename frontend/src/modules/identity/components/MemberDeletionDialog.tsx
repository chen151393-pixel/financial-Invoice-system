import { useRef, useState } from "react";
import { Alert, Button, Dialog } from "../../../shared/components/ui";
import type { AccessUser } from "../types";

export function MemberDeletionDialog({
  user,
  onConfirm,
  onClose,
}: {
  user: AccessUser;
  onConfirm: (requestId: string) => Promise<void>;
  onClose: (refresh: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submitting = useRef(false);

  async function confirm() {
    if (submitting.current || !user.deletion?.allowed) return;
    submitting.current = true;
    setBusy(true);
    try {
      await onConfirm(user.deletion.requestId);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "删除结果待核实，请刷新列表");
      setBusy(false);
    }
  }

  const close = () => onClose(Boolean(error));
  return (
    <Dialog title="删除本地成员" busy={busy} onClose={close}>
      <div className="identity-role-dialog identity-member-deletion">
        <div>
          确认删除 <strong>{user.name}</strong>
          {user.departments.length > 0 && `（${user.departments.join("、")}）`}？
        </div>
        <Alert tone="warning">
          {user.localUsername ? (
            "将注销所有会话并清除密码、角色和授权，保留历史记录。删除后无法恢复或复用用户名，临时停用请到设置权限中关闭启用开关。"
          ) : (
            <>
              删除后将注销此成员的会话，清除个人角色和负责业务。需要恢复时，请在飞书同步页面确认重新导入，再授权并启用。
              飞书通讯录和历史业务记录会保留。
            </>
          )}
        </Alert>
        {error && <Alert tone="danger">{error}</Alert>}
        <div className="identity-role-dialog__actions">
          <Button disabled={busy} onClick={close}>
            {error ? "刷新成员列表" : "取消"}
          </Button>
          {!error && (
            <Button variant="primary" disabled={busy} onClick={() => void confirm()}>
              {busy ? "正在删除…" : "确认删除"}
            </Button>
          )}
        </div>
      </div>
    </Dialog>
  );
}
