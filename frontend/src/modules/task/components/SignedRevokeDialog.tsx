import { useState } from "react";
import { Alert, Button, Dialog } from "../../../shared/components/ui";
import { revokeSignedContract } from "../api/signed-upload";
import type { SignedContract } from "../types/task";
import { formatTime } from "./format";
import "./task-materials.css";

export function SignedRevokeDialog({
  contract,
  onClose,
  onRevoked,
}: {
  contract: SignedContract;
  onClose: () => void;
  onRevoked: (message: string) => void;
}) {
  const [requestId] = useState(() => crypto.randomUUID());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await revokeSignedContract(contract, requestId);
      onRevoked(result.message);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "撤销结果未确认，请刷新后核实。");
      setBusy(false);
    }
  }

  return (
    <Dialog title="撤销回签合同上传" className="it-signed-revoke" onClose={onClose} busy={busy}>
      <div className="it-materials__section">
        <div className="it-materials__file">
          <strong>子采购单 {contract.orderNumber}</strong>
          <span>{contract.filename}</span>
          {contract.uploadedAt && <span>上传时间（北京时间） {formatTime(contract.uploadedAt)}</span>}
        </div>
        <Alert tone="warning">
          撤销后，该子采购单将显示为「尚未上传」。共享盘原件和上传记录会保留，重新上传将另存为新文件。
        </Alert>
        {error && <Alert tone="danger">{error}</Alert>}
        <div className="it-materials__heading">
          <Button disabled={busy} onClick={onClose}>
            取消
          </Button>
          <Button variant="primary" disabled={busy} onClick={() => void submit()}>
            {busy ? "正在撤销…" : "确认撤销上传"}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
