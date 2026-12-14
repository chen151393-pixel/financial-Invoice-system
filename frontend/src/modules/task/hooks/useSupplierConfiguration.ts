import { useEffect, useRef, useState } from "react";
import { HttpError } from "../../../shared/api/http";
import {
  getSupplierConfiguration,
  previewSupplierConfiguration,
  saveSupplierConfiguration,
} from "../api/supplier-configuration";
import { matchWecomGroups } from "../api/supplier-group";
import type { ConfigurationChange, ConfigurationDetail } from "../types/supplier-configuration";

export function useSupplierConfiguration(
  id: string,
  businessLine: string,
  onSaved: (message: string) => void,
) {
  const [state, setState] = useState<
    { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: ConfigurationDetail }
  >({ kind: "loading" });
  const [revision, reload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [needsVerification, setNeedsVerification] = useState(false);
  const lock = useRef(false);
  const verification = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void getSupplierConfiguration(id, businessLine, controller.signal)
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
  }, [id, businessLine, revision]);
  function refresh() {
    if (lock.current) return;
    verification.current = false;
    setNeedsVerification(false);
    setError("");
    setState({ kind: "loading" });
    reload((value) => value + 1);
  }
  async function save(body: ConfigurationChange) {
    if (lock.current || verification.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    let saving = false;
    try {
      const { previewToken } = await previewSupplierConfiguration(body);
      saving = true;
      const result = await saveSupplierConfiguration(body, previewToken);
      onSaved(result.message);
    } catch (reason) {
      const uncertain = saving && (!(reason instanceof HttpError) || reason.status >= 500);
      verification.current = uncertain;
      setNeedsVerification(uncertain);
      const message = reason instanceof Error ? reason.message : "配置保存失败";
      setError(uncertain ? `${message}。请先重新读取并核实保存结果。` : message);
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
    needsVerification,
    refresh,
    save,
  };
}
