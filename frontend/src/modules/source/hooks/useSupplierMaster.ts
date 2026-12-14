import { useRef, useState } from "react";
import { saveSupplierMaster, type SupplierMasterDraft } from "../api/supplier-api";

export function useSupplierMaster(businessLine: "trade" | "ecommerce", onSaved: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  async function save(draft: SupplierMasterDraft) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await saveSupplierMaster(draft, businessLine);
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "供应商保存失败，请刷新核实");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return { busy, error, save };
}
