import { useEffect, useId, useRef, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  CardContent,
  CardFooter,
  CardHeader,
  Field,
  SectionTitle,
} from "../../../shared/components/ui";
import type { ConfigurationChange, ConfigurationDetail } from "../types/supplier-configuration";
import type { SupplierGroupMatchQuery, WecomGroupPage, GroupFields } from "../types/supplier-group";
import type { OwnerItem } from "../types/supplier-owner";
import { SupplierMemberSelect } from "./SupplierMemberSelect";
import { SupplierOwnerHistory } from "./SupplierOwnerHistory";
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
  const { profile, options } = detail;
  const owner = detail.owners[0] ?? null;
  const formId = useId();
  const notifyInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    notifyInput.current?.focus();
  }, []);
  const [notifyEnabled, setNotify] = useState(profile.notify.enabled);
  const [group, setGroup] = useState<GroupFields | null>(profile.binding ?? null);
  const [memberId, setMemberId] = useState(owner?.current?.memberId || "");
  const [effectiveDate, setDate] = useState(options.today);
  const [reason, setReason] = useState("");
  const [history, setHistory] = useState<OwnerItem | null>(null);
  const disabled = busy || !detail.manage.allowed;
  const memberChanged = memberId !== "" && memberId !== (owner?.current?.memberId || "");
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
          className="supplier-configuration__form"
          onSubmit={(event) => {
            event.preventDefault();
            if (disabled || needsVerification) return;
            onSave({
              businessLine: profile.businessLine || "trade",
              supplierId: Number(profile.supplierId),
              notifyEnabled,
              notifyRevision: profile.notify.revision,
              chatId: group?.chatId ?? null,
              groupRevision: profile.binding?.revision ?? 0,
              ownerChanges:
                owner && memberChanged
                  ? [
                      {
                        memberId: Number(memberId),
                        revision: owner.revision,
                        effectiveDate,
                        reason,
                      },
                    ]
                  : [],
            });
          }}
        ></form>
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
        <fieldset disabled={disabled} className="supplier-configuration__fields">
          <section className="supplier-configuration__owners">
            <SectionTitle
              title="采购负责人"
              actions={
                owner ? (
                  <Button size="sm" disabled={disabled} onClick={() => setHistory(owner)}>
                    人员历史
                  </Button>
                ) : undefined
              }
            />
            <SupplierMemberSelect
              businessLine={profile.businessLine || "trade"}
              label="负责人"
              form={formId}
              value={memberId}
              valueName={owner?.current?.memberId === memberId ? owner.current.memberName : undefined}
              disabled={disabled}
              onChange={setMemberId}
            />
            <div className="supplier-configuration__owner-fields">
              <Field label="本次人员调整生效日期">
                <input
                  form={formId}
                  type="date"
                  value={effectiveDate}
                  onChange={(event) => setDate(event.target.value)}
                />
              </Field>
              <Field label="人员调整备注（选填）" grow>
                <input
                  form={formId}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  placeholder="可填写分工或调整原因，留空也可保存"
                />
              </Field>
            </div>
            <p className="supplier-owner-help">
              供应商级唯一负责人，适用于当前业务线下的全部采购抬头；未改动负责人或留空保存均不调整人员分工。
            </p>
            <p className="supplier-owner-help">
              仅可选择负责{profile.businessLine === "ecommerce" ? "电商" : "外贸"}
              业务的采购部门及下级部门在职成员。点击下拉箭头查看候选，也可输入姓名搜索。人员分工在“人员与权限”维护。
            </p>
          </section>
        </fieldset>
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
          <Button form={formId} type="submit" variant="primary" disabled={disabled || needsVerification}>
            {busy ? "保存中…" : "确认"}
          </Button>
        </div>
      </CardFooter>
      {history && <SupplierOwnerHistory item={history} onClose={() => setHistory(null)} />}
    </div>
  );
}
