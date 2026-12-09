import { useEffect, useState } from "react";
import { Button, Dialog, EmptyState, ErrorState, Skeleton, Field } from "../../../shared/components/ui";
import { useSupplierConfiguration } from "../hooks/useSupplierConfiguration";
import { SupplierConfigurationForm } from "./SupplierConfigurationForm";
import "./supplier-configuration.css";
import "../pages/supplier-owners.css";

export function SupplierConfigurationDialog({
  supplierId,
  businessLine,
  companyId,
  onSaved,
  onBusy,
  onClose,
}: {
  supplierId: string;
  businessLine: string;
  companyId?: number;
  onSaved: (message: string) => void;
  onBusy: (busy: boolean) => void;
  onClose: () => void;
}) {
  const [company, setCompany] = useState(companyId);
  const { searchWecom, state, revision, busy, error, preview, invalidate, refresh, inspect, save } =
    useSupplierConfiguration(supplierId, businessLine, onSaved, company);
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
      ) : company === undefined && !state.data.options.companies.length ? (
        <EmptyState title="暂无可用采购抬头" description="请先同步采购抬头来源，再维护当前供应商。" />
      ) : company === undefined ? (
        <Field label="选择采购抬头">
          <select
            value=""
            onChange={(event) => {
              refresh();
              setCompany(Number(event.target.value));
            }}
          >
            <option value="" disabled>
              请选择本次维护的采购抬头
            </option>
            {state.data.options.companies.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </Field>
      ) : (
        <SupplierConfigurationForm
          searchWecom={searchWecom}
          key={`${company}:${revision}`}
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
