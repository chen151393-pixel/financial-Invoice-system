import { useEffect, useId, useRef, useState } from "react";
import {
  Alert,
  Button,
  CardContent,
  CardFooter,
  Dialog,
  Field,
  SectionTitle,
} from "../../../shared/components/ui";
import {
  searchCreationGroups,
  useSupplierCreation,
  type CreateSupplierMaster,
} from "../hooks/useSupplierCreation";
import type { GroupFields } from "../types/supplier-group";
import { SupplierMemberSelect } from "./SupplierMemberSelect";
import { SupplierNotificationFields } from "./SupplierNotificationFields";
import "./supplier-configuration.css";
import "./supplier-creation.css";
import "../pages/supplier-owners.css";

export function SupplierCreationDialog({
  createMaster,
  onClose,
  onSaved,
  businessLine = "ecommerce",
}: {
  createMaster: CreateSupplierMaster;
  onClose: () => void;
  onSaved: () => void;
  businessLine?: "trade" | "ecommerce";
}) {
  const [name, setName] = useState("");
  const [notifyEnabled, setNotify] = useState(true);
  const [group, setGroup] = useState<GroupFields | null>(null);
  const [memberId, setMemberId] = useState("");
  const [effectiveDate, setDate] = useState("");
  const [reason, setReason] = useState("");
  const { busy, error, supplierId, needsVerification, save } = useSupplierCreation(
    createMaster,
    onSaved,
    businessLine,
  );
  const lineName = businessLine === "trade" ? "外贸" : "电商";
  const formId = useId();
  const helpId = useId();
  const nameInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    nameInput.current?.focus();
  }, []);
  const disabled = busy || needsVerification;
  return (
    <Dialog
      title={`新增${lineName}供应商`}
      busy={busy}
      onClose={onClose}
      className="supplier-creation-dialog"
    >
      <div className="supplier-configuration supplier-creation">
        <CardContent>
          <form
            id={formId}
            onSubmit={(event) => {
              event.preventDefault();
              void save({ name, notifyEnabled, group, memberId, effectiveDate, reason });
            }}
          >
            <Field label="供应商名称（必填）">
              <input
                ref={nameInput}
                value={name}
                disabled={disabled || supplierId !== null}
                onChange={(event) => setName(event.target.value)}
                aria-describedby={helpId}
                placeholder="填写供应商完整名称"
              />
            </Field>
            <p id={helpId} className="supplier-owner-help">
              {businessLine === "trade"
                ? "业务归属：外贸。本地手工建档，不写入 NS；已有同名外贸供应商请直接维护。"
                : "业务归属：电商。无需 NS 供应商 ID；与外贸同名的供应商分别保存。"}
            </p>
          </form>
          <p className="supplier-owner-help">
            以下配置均为选填，可只填写供应商名称保存，稍后在“维护配置”中补充。
          </p>
          <SupplierNotificationFields
            optional
            directory
            supplier={{
              supplierId: supplierId === null ? "" : String(supplierId),
              supplierName: name,
              businessLine,
              account: "",
            }}
            notifyEnabled={notifyEnabled}
            group={group}
            disabled={disabled}
            onNotify={setNotify}
            onGroup={setGroup}
            searchWecom={searchCreationGroups}
          />
          <section className="supplier-configuration__owners">
            <SectionTitle title="采购负责人（选填）" />
            <SupplierMemberSelect
              businessLine={businessLine}
              value={memberId}
              disabled={disabled}
              form={formId}
              onChange={setMemberId}
            />
            {memberId && (
              <div className="supplier-configuration__owner-fields">
                <Field label="生效日期（选填，默认当天）">
                  <input
                    form={formId}
                    type="date"
                    disabled={disabled}
                    value={effectiveDate}
                    onChange={(event) => setDate(event.target.value)}
                  />
                </Field>
                <Field label="人员分工备注（选填）" grow>
                  <input
                    form={formId}
                    disabled={disabled}
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    placeholder="可填写分工或安排原因"
                  />
                </Field>
              </div>
            )}
            <p className="supplier-owner-help">
              可留空。仅可选择负责{lineName}业务的采购部门及下级部门在职成员。
            </p>
          </section>
          {supplierId !== null && !error && <Alert>供应商已建档，正在保存选填配置。</Alert>}
          {error && (
            <Alert
              tone="danger"
              title={supplierId === null ? "供应商保存未完成" : "供应商已建档，配置保存未完成"}
            >
              {error}
            </Alert>
          )}
        </CardContent>
        <CardFooter>
          <span className="supplier-owner-help" role="status">
            {busy ? "正在保存，请稍候…" : "保存不会发送消息。"}
          </span>
          <div className="supplier-configuration__actions">
            <Button disabled={busy} onClick={onClose}>
              {supplierId !== null || needsVerification ? "关闭" : "取消"}
            </Button>
            <Button form={formId} type="submit" variant="primary" disabled={disabled}>
              {busy ? "保存中…" : supplierId === null ? "保存供应商" : "重试保存配置"}
            </Button>
          </div>
        </CardFooter>
      </div>
    </Dialog>
  );
}
