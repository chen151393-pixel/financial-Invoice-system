import { useEffect } from "react";
import { Button, Dialog, ErrorState, Skeleton } from "../../../shared/components/ui";
import { useSupplierConfiguration } from "../hooks/useSupplierConfiguration";
import { SupplierConfigurationForm } from "./SupplierConfigurationForm";
import "./supplier-configuration.css";
import "../pages/supplier-owners.css";

export function SupplierConfigurationDialog({
  supplierId,
  businessLine,
  onSaved,
  onBusy,
  onClose,
}: {
  supplierId: string;
  businessLine: string;
  onSaved: (message: string) => void;
  onBusy: (busy: boolean) => void;
  onClose: () => void;
}) {
  const { searchWecom, state, revision, busy, error, preview, invalidate, refresh, inspect, save } =
    useSupplierConfiguration(supplierId, businessLine, onSaved);
  useEffect(() => {
    onBusy(busy);
    return () => onBusy(false);
  }, [busy, onBusy]);
  return (
    <Dialog
      title={`${businessLine === "ecommerce" ? "电商" : "外贸"}供应商采购配置`}
      className="supplier-configuration-dialog"
      busy={busy}
      onClose={onClose}
      actions={
        <Button variant="ghost" disabled={busy || state.kind === "loading"} onClick={refresh}>
          重新读取
        </Button>
      }
    >
      {state.kind === "loading" ? (
        <Skeleton label="正在读取供应商通知、企微群和人员分工" />
      ) : state.kind === "error" ? (
        <ErrorState
          title="供应商配置暂时无法加载"
          message={state.message}
          action={<Button onClick={refresh}>重新加载</Button>}
        />
      ) : (
        <SupplierConfigurationForm
          searchWecom={searchWecom}
          key={revision}
          detail={state.data}
          busy={busy}
          error={error}
          preview={preview}
          onInvalidate={invalidate}
          onPreview={(body) => void inspect(body)}
          onSave={() => void save()}
          onClose={onClose}
        />
      )}
    </Dialog>
  );
}
