import { matchWecomGroups } from "../api/supplier-group";
import { useEffect, useRef, useState } from "react";
import {
  getSupplierConfiguration,
  previewSupplierConfiguration,
  saveSupplierConfiguration,
} from "../api/supplier-configuration";
import type {
  ConfigurationChange,
  ConfigurationDetail,
  ConfigurationPreview,
} from "../types/supplier-configuration";

export function useSupplierConfiguration(
  id: string,
  businessLine: string,
  onSaved: (message: string) => void,
  companyId?: number,
) {
  const [state, setState] = useState<
    { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: ConfigurationDetail }
  >({ kind: "loading" });
  const [revision, reload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<ConfigurationPreview | null>(null);
  const draft = useRef<ConfigurationChange | null>(null);
  const lock = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void getSupplierConfiguration(id, businessLine, controller.signal, companyId)
      .then((data) => {
        if (active) setState({ kind: "ready", data });
      })
      .catch((reason: unknown) => {
        if (active)
          setState({ kind: "error", message: reason instanceof Error ? reason.message : "配置读取失败" });
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [id, businessLine, revision, companyId]);
  function invalidate() {
    setPreview(null);
    setError("");
    draft.current = null;
  }
  function refresh() {
    invalidate();
    setState({ kind: "loading" });
    reload((value) => value + 1);
  }
  async function inspect(body: ConfigurationChange) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    invalidate();
    try {
      const result = await previewSupplierConfiguration(body);
      draft.current = body;
      setPreview(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "配置预览失败");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  async function save() {
    if (lock.current || !draft.current || !preview) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const result = await saveSupplierConfiguration(draft.current, preview.previewToken);
      invalidate();
      onSaved(result.message);
      refresh();
    } catch (reason) {
      setPreview(null);
      draft.current = null;
      setError(reason instanceof Error ? reason.message : "配置保存失败，请重新读取核实");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return {
    searchWecom: matchWecomGroups,
    state,
    revision,
    busy,
    error,
    preview,
    invalidate,
    refresh,
    inspect,
    save,
  };
}
