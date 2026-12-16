import { useEffect, useId, useRef, useState } from "react";
import { Alert, Badge, Button, CardContent, CardFooter, CardHeader } from "../../../shared/components/ui";
import { useSupplierOwnerDraft } from "../hooks/useSupplierOwnerDraft";
import type { ConfigurationChange, ConfigurationDetail } from "../types/supplier-configuration";
import type { SupplierGroupMatchQuery, WecomGroupPage, GroupFields } from "../types/supplier-group";
import { SupplierOwnerFields } from "./SupplierOwnerFields";
import { SupplierNotificationFields } from "./SupplierNotificationFields";

export function SupplierConfigurationForm({
  searchWecom,
  detail,
  busy,
  error,
  needsVerification,
  onSave,
  onClose,
}: {
  searchWecom: (query: SupplierGroupMatchQuery, signal?: AbortSignal) => Promise<WecomGroupPage>;
  detail: ConfigurationDetail;
  busy: boolean;
  error: string;
  needsVerification: boolean;
  onSave: (body: ConfigurationChange) => void;
  onClose: () => void;
}) {
  const { profile } = detail;
  const draft = useSupplierOwnerDraft(detail);
  const formId = useId();
  const notifyInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    notifyInput.current?.focus();
  }, []);
  const [notifyEnabled, setNotify] = useState(profile.notify.enabled);
  const [group, setGroup] = useState<GroupFields | null>(profile.binding ?? null);
  const disabled = busy || !detail.manage.allowed;
  const submitDisabled = disabled || needsVerification || draft.missingMember;
  return (
    <div className="supplier-configuration" aria-label={`维护${profile.supplierName}的采购配置`}>
      <CardHeader
        title={
          <>
            {profile.supplierName}{" "}
            <Badge tone="info">{profile.businessLine === "ecommerce" ? "电商" : "外贸"}</Badge>
          </>
        }
      />
      <CardContent>
        <form
          id={formId}
          hidden
          onSubmit={(event) => {
            event.preventDefault();
            if (submitDisabled) return;
            onSave({
              businessLine: profile.businessLine || "trade",
              supplierId: Number(profile.supplierId),
              notifyEnabled,
              notifyRevision: profile.notify.revision,
              chatId: group?.chatId ?? null,
              groupRevision: profile.binding?.revision ?? 0,
              ownerChanges: draft.changes(),
            });
          }}
        />
        <SupplierNotificationFields
          supplier={profile}
          notifyEnabled={notifyEnabled}
          group={group}
          disabled={disabled}
          notifyRef={notifyInput}
          searchWecom={searchWecom}
          onNotify={setNotify}
          onGroup={setGroup}
        />
        <SupplierOwnerFields
          draft={draft}
          businessLine={profile.businessLine || "trade"}
          disabled={disabled}
          formId={formId}
        />
        {!detail.manage.allowed && <Alert>{detail.manage.reason}</Alert>}
        {error && (
          <Alert tone="danger" title={needsVerification ? "保存结果待核实" : "配置未保存"}>
            {error}
          </Alert>
        )}
      </CardContent>
      <CardFooter>
        <span className="supplier-owner-help">保存配置不会发送消息。</span>
        <div className="supplier-configuration__actions">
          <Button disabled={busy} onClick={onClose}>
            取消
          </Button>
          <Button form={formId} type="submit" variant="primary" disabled={submitDisabled} aria-busy={busy}>
            {busy ? "保存中…" : "保存配置"}
          </Button>
        </div>
      </CardFooter>
    </div>
  );
}
