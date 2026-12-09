import { useId, useState } from "react";
import { Alert, Button, CardContent, CardFooter, Dialog, Field } from "../../../shared/components/ui";
import { useSupplierMaster } from "../hooks/useSupplierMaster";

export function SupplierMasterEditor({
  initial,
  onClose,
  onSaved,
}: {
  initial?: { supplierId: number; name: string; revision: number };
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const { busy, error, save } = useSupplierMaster(onSaved);
  const helpId = useId();
  return (
    <Dialog title={initial ? "维护电商供应商" : "新增电商供应商"} busy={busy} onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void save({ supplierId: initial?.supplierId, name, revision: initial?.revision ?? 0 });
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
          <p id={helpId}>业务归属：电商。无需 NS 供应商 ID；与外贸同名的供应商分别保存。</p>
          <Alert>
            建档后，在“人员关联”中按采购抬头指定负责人；开票群与通知偏好适用于该电商供应商的全部抬头。
          </Alert>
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
