import { useEffect, useId, useRef, type ReactNode } from "react";
import { Button } from "../Button";

/** 模态弹窗：打开后焦点进入弹窗、背景不可操作，关闭后焦点回到触发控件；提交期间（busy）不能关闭。 */
export function Dialog({
  title,
  onClose,
  children,
  actions,
  busy = false,
  className = "",
  placement = "center",
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  actions?: ReactNode;
  busy?: boolean;
  className?: string;
  placement?: "center" | "right";
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const closeButton = (
    <Button disabled={busy} onClick={onClose}>
      关闭
    </Button>
  );
  useEffect(() => {
    const trigger = document.activeElement;
    const dialog = ref.current;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`ui-dialog ${className}`.trim()}
      data-placement={placement}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // React 会冒泡原生 cancel，嵌套弹窗只处理自身关闭，避免同时关闭外层草稿。
        event.stopPropagation();
        if (busy) event.preventDefault();
        else onClose();
      }}
    >
      <header className="ui-dialog__header">
        <h3 id={titleId}>{title}</h3>
        {actions ? (
          <div className="ui-dialog__actions">
            {actions}
            {closeButton}
          </div>
        ) : (
          closeButton
        )}
      </header>
      {children}
    </dialog>
  );
}
