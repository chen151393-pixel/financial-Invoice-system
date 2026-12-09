import { useState } from "react";
import { Alert, Button, Dialog, Field } from "../../../shared/components/ui";
import {
  demoPurchasers,
  demoWecomGroups,
  type SupplierDemoDraft,
  type SupplierExample,
} from "./business-suppliers-demo-data";

export function SupplierConfigurationDemo({
  record,
  companyNames,
  onApply,
  onClose,
}: {
  record: SupplierExample;
  companyNames: readonly string[];
  onApply: (draft: SupplierDemoDraft) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<SupplierDemoDraft>({
    ownerId: record.ownerId,
    groupId: record.groupId,
    notifyEnabled: record.notifyEnabled,
  });
  const label = record.businessLine === "ecommerce" ? "电商" : "外贸";
  const selectedGroup = demoWecomGroups.find((group) => group.id === draft.groupId);
  return (
    <Dialog title={`${label}供应商配置 · 演练`} onClose={onClose}>
      <form
        className="supplier-business-demo__body"
        onSubmit={(event) => {
          event.preventDefault();
          onApply(draft);
        }}
      >
        <dl className="supplier-business-demo__facts">
          <div>
            <dt>当前业务线</dt>
            <dd>{label}</dd>
          </div>
          <div>
            <dt>供应商</dt>
            <dd>{record.supplier}</dd>
          </div>
          <div>
            <dt>当前业务抬头</dt>
            <dd>{record.company}</dd>
          </div>
        </dl>
        <fieldset className="supplier-business-demo__section">
          <legend>采购人员</legend>
          <p>仅调整当前业务线、当前供应商在“{record.company}”下的负责人。</p>
          <div className="ui-filter-bar">
            <Field label="采购负责人">
              <select
                value={draft.ownerId}
                onChange={(event) => setDraft((current) => ({ ...current, ownerId: event.target.value }))}
              >
                <option value="">未指定</option>
                {demoPurchasers.map((member) => (
                  <option key={member.id} value={member.id}>
                    {member.name}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        </fieldset>
        <fieldset className="supplier-business-demo__section">
          <legend>是否通知开票与企微群</legend>
          <p>
            以下设置适用于当前供应商在{label}业务线下的全部抬头：{companyNames.join("、")}。
          </p>
          <label className="supplier-business-demo__notify">
            <input
              type="checkbox"
              checked={draft.notifyEnabled}
              onChange={(event) =>
                setDraft((current) => ({ ...current, notifyEnabled: event.target.checked }))
              }
            />
            <span>通知供应商开票</span>
          </label>
          <p>
            {draft.notifyEnabled
              ? "已开启通知偏好；应用配置本身不会立即发送消息。"
              : "不通知开票；仍保留采购负责人和企微群配置。"}
          </p>
          <div className="ui-filter-bar">
            <Field label="对应企微开票群">
              <select
                value={draft.groupId}
                onChange={(event) => setDraft((current) => ({ ...current, groupId: event.target.value }))}
              >
                <option value="">暂不配置开票群</option>
                {demoWecomGroups
                  .filter((group) => group.businessLine === record.businessLine)
                  .map((group) => (
                    <option key={group.id} value={group.id}>
                      {group.name}
                    </option>
                  ))}
              </select>
            </Field>
          </div>
          {selectedGroup && <p className="supplier-business-demo__chat">示例群 ID：{selectedGroup.id}</p>}
          {draft.notifyEnabled && !draft.groupId && (
            <Alert tone="warning">
              当前未配置{label}开票群；不会借用另一业务线的群，配置不代表已具备发送条件。
            </Alert>
          )}
        </fieldset>
        <Alert tone="info" title="仅应用到本页示例">
          不保存到业务系统，不发送企微消息；切换业务线、切换页面或刷新后恢复预置样例。
          {record.businessLine === "trade"
            ? "正式外贸现有开关关闭后，后续审核不生成该供应商的新开票任务，已有任务不变。"
            : "电商后续开票流程尚待接入，本配置不影响海关比对和海关审核。"}
        </Alert>
        <div className="supplier-business-demo__actions">
          <Button type="submit" variant="primary">
            应用到本页示例
          </Button>
          <Button onClick={onClose}>取消</Button>
        </div>
      </form>
    </Dialog>
  );
}
