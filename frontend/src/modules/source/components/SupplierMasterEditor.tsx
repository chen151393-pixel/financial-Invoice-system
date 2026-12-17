import { useId, useState } from "react";
import { Alert, Button, CardContent, CardFooter, Dialog, Field } from "../../../shared/components/ui";
import { useSupplierMaster } from "../hooks/useSupplierMaster";
import "./supplier-master-editor.css";

export function SupplierMasterEditor({
  initial,
  businessLine,
  onClose,
  onSaved,
}: {
  initial: { supplierId: number; name: string; revision: number; nsBacked: boolean };
  businessLine: "trade" | "ecommerce";
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(initial.name);
  const { busy, error, save } = useSupplierMaster(businessLine, onSaved);
  const businessLabel = businessLine === "trade" ? "外贸" : "电商";
  const helpId = useId();
  return (
    <Dialog
      title={`修改${businessLabel}供应商名称`}
      busy={busy}
      onClose={onClose}
      className="supplier-master-editor"
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void save({ supplierId: initial.supplierId, name, revision: initial.revision });
        }}
      >
        <CardContent>
          <Field label="供应商名称">
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              disabled={busy}
              aria-describedby={helpId}
              placeholder="填写供应商完整名称"
            />
          </Field>
          <p id={helpId}>
            {initial.nsBacked
              ? "此名称用于本地供应商档案。发票比对继续使用 NS 原名。"
              : `业务归属为${businessLabel}。`}
          </p>
          {error && (
            <Alert tone="danger" title="供应商尚未保存">
              {error}
            </Alert>
          )}
        </CardContent>
        <CardFooter>
          <Button disabled={busy} onClick={onClose}>
            取消
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            {busy ? "保存中…" : "保存供应商"}
          </Button>
        </CardFooter>
      </form>
    </Dialog>
  );
}
