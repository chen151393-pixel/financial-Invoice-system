import { useRef, useState } from "react";
import { HttpError } from "../../../shared/api/http";
import {
  getSupplierConfiguration,
  previewSupplierConfiguration,
  saveSupplierConfiguration,
} from "../api/supplier-configuration";
import { queryWecomGroups } from "../api/supplier-group";
import type { ConfigurationChange } from "../types/supplier-configuration";
import type { GroupFields, SupplierGroupMatchQuery } from "../types/supplier-group";

export interface SupplierCreationDraft {
  name: string;
  notifyEnabled: boolean;
  group: GroupFields | null;
  memberId: string;
  effectiveDate: string;
  reason: string;
}

export type CreateSupplierMaster = (
  draft: {
    name: string;
    revision: number;
  },
  businessLine: "trade" | "ecommerce",
) => Promise<{ supplierId: number }>;

// 新建时直接查群目录，不提交尚不存在的供应商 ID；保存仍由后端实时核验群身份。
export function searchCreationGroups(query: SupplierGroupMatchQuery, signal?: AbortSignal) {
  return queryWecomGroups({ keyword: query.keyword, page: query.page, refresh: query.refresh }, signal);
}

export async function saveCreatedSupplierConfiguration(
  supplierId: number,
  draft: SupplierCreationDraft,
  businessLine: "trade" | "ecommerce" = "ecommerce",
) {
  if (draft.notifyEnabled && !draft.group && !draft.memberId) return;
  const detail = await getSupplierConfiguration(String(supplierId), businessLine);
  // 新建流程只接受初始版本；发生并发维护或保存结果未知时，不把新版本当作覆盖许可。
  const body: ConfigurationChange = {
    supplierId,
    businessLine,
    notifyEnabled: draft.notifyEnabled,
    notifyRevision: 0,
    groupRevision: 0,
    chatId: draft.group?.chatId ?? null,
    ownerChanges: draft.memberId
      ? [
          {
            memberId: Number(draft.memberId),
            revision: 0,
            effectiveDate: draft.effectiveDate || detail.options.today,
            reason: draft.reason,
          },
        ]
      : [],
  };
  const preview = await previewSupplierConfiguration(body);
  return saveSupplierConfiguration(body, preview.previewToken);
}

export function useSupplierCreation(
  createMaster: CreateSupplierMaster,
  onSaved: () => void,
  businessLine: "trade" | "ecommerce" = "ecommerce",
) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [supplierId, setSupplierId] = useState<number | null>(null);
  const [needsVerification, setNeedsVerification] = useState(false);
  const lock = useRef(false);
  const verification = useRef(false);
  const created = useRef<number | null>(null);
  async function save(draft: SupplierCreationDraft) {
    if (lock.current || verification.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      if (created.current === null) {
        const result = await createMaster({ name: draft.name, revision: 0 }, businessLine);
        created.current = result.supplierId;
        setSupplierId(result.supplierId);
      }
      await saveCreatedSupplierConfiguration(created.current, draft, businessLine);
      onSaved();
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "保存失败，请关闭后刷新核实";
      const uncertain = !(reason instanceof HttpError) || reason.status >= 500;
      verification.current = uncertain;
      setNeedsVerification(uncertain);
      setError(
        created.current !== null
          ? `供应商已建档。${message}${uncertain ? "；请关闭后在列表的“维护配置”中读取并核实，勿重复新建。" : "；可保留当前输入重试配置，或关闭后在“维护配置”中处理。"}`
          : `${message}${uncertain ? "；保存结果需核实，请关闭后刷新供应商列表。" : ""}`,
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return { busy, error, supplierId, needsVerification, save };
}
