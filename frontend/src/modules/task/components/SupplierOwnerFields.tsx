import { useEffect, useId, useRef, useState, type MouseEvent } from "react";
import { Alert, Button, Field, Icon, SectionTitle } from "../../../shared/components/ui";
import type { useSupplierOwnerDraft } from "../hooks/useSupplierOwnerDraft";
import type { OwnerItem } from "../types/supplier-owner";
import { SupplierMemberSelect } from "./SupplierMemberSelect";
import { SupplierOwnerHistory } from "./SupplierOwnerHistory";

export function SupplierOwnerFields({
  draft,
  businessLine,
  disabled,
  formId,
}: {
  draft: ReturnType<typeof useSupplierOwnerDraft>;
  businessLine: "ecommerce" | "trade";
  disabled: boolean;
  formId: string;
}) {
  const [picker, setPicker] = useState<"add" | "replace" | null>(null);
  const [history, setHistory] = useState<OwnerItem | null>(null);
  const pickerId = useId();
  const pickerInput = useRef<HTMLSelectElement>(null);
  const titleInput = useRef<HTMLSelectElement>(null);
  const pickerTrigger = useRef<HTMLButtonElement>(null);
  const hasTitles = draft.visible.some((row) => row.purchaseTitle);
  const canAddTitle = draft.availableTitles.length > 0;

  useEffect(() => {
    if (picker) pickerInput.current?.focus();
  }, [picker]);

  function togglePicker(event: MouseEvent<HTMLButtonElement>, mode: "add" | "replace") {
    pickerTrigger.current = event.currentTarget;
    setPicker(picker === mode ? null : mode);
  }

  return (
    <fieldset disabled={disabled} className="supplier-configuration__fields">
      <section className="supplier-configuration__owners">
        <SectionTitle
          title="采购负责人"
          actions={
            <>
              {draft.owner && (
                <Button variant="ghost" size="sm" onClick={() => setHistory(draft.owner ?? null)}>
                  <Icon name="clock" />
                  人员历史
                </Button>
              )}
              {canAddTitle && (
                <Button
                  size="sm"
                  aria-expanded={picker === "add"}
                  aria-controls={picker === "add" ? pickerId : undefined}
                  onClick={(event) => togglePicker(event, "add")}
                >
                  <Icon name="plus" />
                  新增抬头
                </Button>
              )}
            </>
          }
        />
        {(hasTitles || picker) && (
          <div className="supplier-configuration__title-editor">
            {hasTitles && (
              <div className="supplier-configuration__title-controls">
                <Field label="采购抬头" grow>
                  <select
                    ref={titleInput}
                    value={draft.title}
                    onChange={(event) => {
                      draft.setTitle(event.target.value);
                      setPicker(null);
                    }}
                  >
                    {draft.visible.map((row) => (
                      <option key={row.purchaseTitle ?? ""} value={row.purchaseTitle ?? ""}>
                        {row.purchaseTitle || "供应商默认分工"}
                        {row.current ? ` · ${row.current.memberName}` : ""}
                      </option>
                    ))}
                  </select>
                </Field>
                {draft.title && (
                  <div className="supplier-configuration__title-actions">
                    <Button
                      disabled={!canAddTitle}
                      aria-expanded={picker === "replace"}
                      aria-controls={picker === "replace" ? pickerId : undefined}
                      onClick={(event) => togglePicker(event, "replace")}
                    >
                      更换抬头
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() => {
                        draft.removeTitle();
                        setPicker(null);
                        titleInput.current?.focus();
                      }}
                    >
                      取消该抬头分工
                    </Button>
                  </div>
                )}
              </div>
            )}
            {picker && canAddTitle && (
              <Field label={picker === "replace" ? "更换为" : "新增采购抬头"}>
                <select
                  ref={pickerInput}
                  id={pickerId}
                  value=""
                  onKeyDown={(event) => {
                    if (event.key !== "Escape") return;
                    event.preventDefault();
                    setPicker(null);
                    pickerTrigger.current?.focus();
                  }}
                  onChange={(event) => {
                    draft.changeTitle(event.target.value, picker === "replace");
                    setPicker(null);
                    (titleInput.current ?? pickerTrigger.current)?.focus();
                  }}
                >
                  <option value="" disabled>
                    请选择采购抬头
                  </option>
                  {draft.availableTitles.map((title) => (
                    <option key={title} value={title}>
                      {title}
                    </option>
                  ))}
                </select>
              </Field>
            )}
          </div>
        )}
        <SupplierMemberSelect
          key={draft.title}
          businessLine={businessLine}
          label="负责人"
          form={formId}
          value={draft.memberId}
          valueName={draft.memberName}
          disabled={disabled}
          onChange={draft.setMember}
        />
        <div className="supplier-configuration__owner-fields">
          <Field label="本次人员调整生效日期">
            <input
              form={formId}
              type="date"
              value={draft.effectiveDate}
              onChange={(event) => draft.setDate(event.target.value)}
            />
          </Field>
          <Field label="人员调整备注（选填）" grow>
            <input
              form={formId}
              value={draft.reason}
              onChange={(event) => draft.setReason(event.target.value)}
              placeholder="可填写分工或调整原因，留空也可保存"
            />
          </Field>
        </div>
        {draft.removedTitles.length > 0 && (
          <Alert tone="warning">保存后，将按所选日期取消 {draft.removedTitles.join("、")} 的独立分工。</Alert>
        )}
        {draft.missingMember && (
          <p className="supplier-owner-help" role="status">
            请为新增抬头选择采购负责人。
          </p>
        )}
        <p className="supplier-owner-help">
          {hasTitles
            ? "有单独分工的抬头优先使用该负责人，其余抬头使用供应商默认分工。本次变更共用一个生效日期。"
            : "此供应商后续的开票任务由该采购负责人跟进。"}
        </p>
        <p className="supplier-owner-help">
          仅可选择负责{businessLine === "ecommerce" ? "电商" : "外贸"}
          业务的采购部门及下级部门在职成员，人员范围在「人员与权限」维护。
        </p>
      </section>
      {history && <SupplierOwnerHistory item={history} onClose={() => setHistory(null)} />}
    </fieldset>
  );
}
