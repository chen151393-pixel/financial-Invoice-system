import { Badge, Button, DataTable, TableSelect } from "../../../shared/components/ui";
import type { ConfigurationOwnerDraft } from "../types/supplier-configuration";
import type { OwnerItem, OwnerOptions } from "../types/supplier-owner";
import { SupplierMemberSelect } from "./SupplierMemberSelect";

export function SupplierConfigurationOwners({
  formId,
  rows,
  options,
  disabled,
  onChange,
  onHistory,
  onRemove,
}: {
  formId: string;
  rows: ConfigurationOwnerDraft[];
  options: OwnerOptions;
  disabled: boolean;
  onChange: (key: string, patch: Partial<ConfigurationOwnerDraft>) => void;
  onHistory: (item: OwnerItem) => void;
  onRemove: (key: string) => void;
}) {
  return (
    <DataTable
      label="当前供应商的采购人员关联"
      minWidth={640}
      density="compact"
      rows={rows}
      rowKey={(row) => row.key}
      columns={[
        {
          key: "company",
          header: "采购抬头",
          render: (row) =>
            row.existing ? (
              <span>{row.existing.companyName}</span>
            ) : (
              <TableSelect
                form={formId}
                aria-label="新增关联的采购抬头"
                value={row.companyId}
                disabled={disabled}
                onChange={(event) => onChange(row.key, { companyId: event.target.value })}
              >
                <option value="">请选择抬头</option>
                {options.companies.map((company) => (
                  <option key={company.id} value={company.id}>
                    {company.name}
                  </option>
                ))}
              </TableSelect>
            ),
        },
        {
          key: "member",
          header: "采购负责人",
          render: (row) => (
            <SupplierMemberSelect
              businessLine={options.businessLine || "trade"}
              label={`${row.existing?.companyName || "新增抬头"}的采购负责人`}
              value={row.memberId}
              valueName={
                options.members.find((member) => String(member.id) === row.memberId)?.name ||
                (row.memberId === row.existing?.current?.memberId
                  ? row.existing.current.memberName
                  : undefined)
              }
              table
              form={formId}
              disabled={disabled}
              onChange={(memberId) => onChange(row.key, { memberId })}
            />
          ),
        },
        {
          key: "current",
          header: "生效安排",
          render: (row) => (
            <div>
              <Badge tone={row.existing?.current ? "success" : "warning"}>
                {row.existing?.current ? "当前生效" : "未分配"}
              </Badge>
              {row.existing?.current && (
                <div className="supplier-owner-secondary">{row.existing.current.effectiveDate} 起</div>
              )}
              {row.existing?.scheduled.map((item) => (
                <div key={item.id} className="supplier-owner-secondary">
                  {item.effectiveDate} 起：{item.memberName}
                </div>
              ))}
            </div>
          ),
        },
        {
          key: "history",
          header: "记录",
          render: (row) =>
            row.existing ? (
              <Button
                size="sm"
                disabled={disabled}
                onClick={() => {
                  if (row.existing) onHistory(row.existing);
                }}
              >
                历史
              </Button>
            ) : (
              <Button size="sm" disabled={disabled} onClick={() => onRemove(row.key)}>
                取消新增
              </Button>
            ),
        },
      ]}
    />
  );
}
