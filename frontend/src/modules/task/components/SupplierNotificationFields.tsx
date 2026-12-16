import { useRef, useState, type Ref } from "react";
import { Button, Field, SectionTitle } from "../../../shared/components/ui";
import type {
  GroupFields,
  SupplierGroupMatchQuery,
  SupplierOption,
  WecomGroupPage,
} from "../types/supplier-group";
import { WecomGroupPicker } from "./WecomGroupPicker";

export function SupplierNotificationFields({
  supplier,
  notifyEnabled,
  group,
  disabled,
  onNotify,
  onGroup,
  searchWecom,
  notifyRef,
  directory = false,
  optional = false,
}: {
  supplier: SupplierOption;
  notifyEnabled: boolean;
  group: GroupFields | null;
  disabled: boolean;
  onNotify: (enabled: boolean) => void;
  onGroup: (group: GroupFields | null) => void;
  searchWecom: (query: SupplierGroupMatchQuery, signal?: AbortSignal) => Promise<WecomGroupPage>;
  notifyRef?: Ref<HTMLInputElement>;
  directory?: boolean;
  optional?: boolean;
}) {
  const [picker, setPicker] = useState(false);
  const groupInput = useRef<HTMLInputElement>(null);
  const pickerButton = useRef<HTMLButtonElement>(null);
  return (
    <section className="supplier-configuration__notifications">
      <SectionTitle title={optional ? "通知开票与企微群（选填）" : "通知开票与企微群"} />
      <p className="supplier-owner-help">
        {supplier.businessLine === "ecommerce"
          ? "适用于当前供应商需要开票的采购抬头。"
          : "适用于当前供应商的全部采购抬头。"}
      </p>
      <div className="supplier-configuration__notification-fields">
        <div className="supplier-configuration__notify-setting">
          <div className="supplier-configuration__notify-field">
            <span className="supplier-owner-help">是否通知开票</span>
            <label className="supplier-owner-check">
              <input
                ref={notifyRef}
                aria-label="通知供应商开票"
                type="checkbox"
                checked={notifyEnabled}
                disabled={disabled}
                onChange={(event) => onNotify(event.target.checked)}
              />
              <span>通知供应商开票</span>
            </label>
          </div>
          <p className="supplier-owner-help">
            {supplier.businessLine === "ecommerce"
              ? "保存通知偏好不会发送消息。"
              : "外贸关闭通知后，后续审核不再生成该供应商的新开票任务，已有任务不变。"}
          </p>
        </div>
        <div className="supplier-configuration__group-setting">
          <div className="supplier-configuration__group-control">
            <Field label="当前企微开票群" grow>
              <input readOnly value={group?.groupName || "尚未绑定企微开票群"} />
            </Field>
            <Button
              disabled={disabled}
              aria-expanded={picker}
              onClick={(event) => {
                pickerButton.current = event.currentTarget;
                setPicker((value) => !value);
              }}
            >
              {picker ? "收起群查询" : group ? "更换企微群" : "绑定企微群"}
            </Button>
            {optional && group && (
              <Button disabled={disabled} onClick={() => onGroup(null)}>
                清除选择
              </Button>
            )}
          </div>
          {group && (
            <p className="supplier-owner-help">
              群主：{group.employee}（{group.userid}）
            </p>
          )}
          <p className="supplier-owner-help">开票群随通知开关启停，关闭通知保留群绑定。</p>
        </div>
      </div>
      {picker && (
        <WecomGroupPicker
          supplier={supplier}
          selectedId={group?.chatId}
          search={searchWecom}
          directory={directory}
          disabled={disabled}
          inputRef={groupInput}
          onChoose={(chosen) => {
            onGroup(chosen);
            setPicker(false);
            pickerButton.current?.focus();
          }}
        />
      )}
    </section>
  );
}
