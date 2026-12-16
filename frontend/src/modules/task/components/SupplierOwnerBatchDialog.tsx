import { useCallback, useEffect, useState } from "react";
import { Button, Dialog, ErrorState, Skeleton } from "../../../shared/components/ui";
import { getOwnerOptions } from "../api/supplier-owner";
import type { OwnerItem, OwnerOptions } from "../types/supplier-owner";
import { SupplierOwnerEditor } from "./SupplierOwnerEditor";
import "../pages/supplier-owners.css";

export function SupplierOwnerBatchDialog({
  items,
  businessLine,
  onClose,
  onSaved,
  onBusy,
}: {
  items: OwnerItem[];
  businessLine: "trade" | "ecommerce";
  onClose: () => void;
  onSaved: (message: string) => void;
  onBusy: (busy: boolean) => void;
}) {
  const [options, setOptions] = useState<OwnerOptions | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const changeBusy = useCallback(
    (value: boolean) => {
      setBusy(value);
      onBusy(value);
    },
    [onBusy],
  );
  useEffect(() => {
    const controller = new AbortController();
    void getOwnerOptions(controller.signal, businessLine).then(
      (data) => {
        if (!controller.signal.aborted) setOptions(data);
      },
      (failure: unknown) => {
        if (!controller.signal.aborted)
          setError(failure instanceof Error ? failure.message : "采购人员选项读取失败");
      },
    );
    return () => controller.abort();
  }, [businessLine, attempt]);
  return (
    <Dialog
      title={businessLine === "ecommerce" ? "批量更换默认负责人" : "批量更换负责人"}
      className="supplier-owner-batch-dialog"
      busy={busy}
      onClose={onClose}
    >
      {error ? (
        <ErrorState
          title="人员选项暂时无法加载"
          message={error}
          action={
            <Button
              onClick={() => {
                setError("");
                setAttempt((value) => value + 1);
              }}
            >
              重新读取
            </Button>
          }
        />
      ) : !options ? (
        <Skeleton label="正在读取采购负责人和生效日期" />
      ) : (
        <SupplierOwnerEditor
          embedded
          items={items}
          options={options}
          onBusy={changeBusy}
          onClose={onClose}
          onSaved={onSaved}
        />
      )}
    </Dialog>
  );
}
