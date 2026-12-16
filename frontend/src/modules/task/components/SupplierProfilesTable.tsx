import { Badge, Button, DataTable, type Column } from "../../../shared/components/ui";
import type { SupplierProfile } from "../types/supplier-group";
import type { OwnerItem } from "../types/supplier-owner";
import { formatTime } from "./format";

interface ProfileRow {
  key: string;
  profile: SupplierProfile;
  owner?: OwnerItem;
}

export function SupplierProfilesTable({
  items,
  disabled,
  selectedId,
  onEdit,
  onEditMaster,
  selected = [],
  onSelect,
}: {
  items: SupplierProfile[];
  disabled: boolean;
  selectedId?: string;
  onEdit: (item: SupplierProfile) => void;
  onEditMaster?: (item: SupplierProfile) => void;
  selected?: string[];
  onSelect?: (ids: string[]) => void;
}) {
  const rows = items.map<ProfileRow>((profile) => ({
    key: profile.supplierId,
    profile,
    owner: profile.owners?.find((owner) => !owner.purchaseTitle),
  }));
  const selectable = rows.filter((row) => row.owner);
  const allSelected = selectable.length > 0 && selectable.every((row) => selected.includes(row.key));
  const columns: Column<ProfileRow>[] = [
    {
      key: "selection",
      width: "44px",
      header: (
        <input
          type="checkbox"
          aria-label="选择本页全部供应商"
          checked={allSelected}
          ref={(element) => {
            if (element)
              element.indeterminate = !allSelected && selectable.some((row) => selected.includes(row.key));
          }}
          disabled={disabled || !onSelect || !selectable.length}
          onChange={(event) => onSelect?.(event.target.checked ? selectable.map((row) => row.key) : [])}
        />
      ),
      render: (row) => (
        <input
          type="checkbox"
          aria-label={`选择供应商 ${row.profile.supplierName}`}
          checked={selected.includes(row.key)}
          disabled={disabled || !onSelect || !row.owner}
          onChange={(event) =>
            onSelect?.(
              event.target.checked ? [...selected, row.key] : selected.filter((key) => key !== row.key),
            )
          }
        />
      ),
    },
    {
      key: "businessLine",
      header: "业务归属",
      width: "88px",
      render: ({ profile }) => (
        <Badge tone="neutral" dot={false}>
          {profile.businessLine === "trade"
            ? "外贸"
            : profile.businessLine === "ecommerce"
              ? "电商"
              : "未标注"}
        </Badge>
      ),
    },
    {
      key: "supplier",
      header: "供应商",
      render: ({ profile }) => (
        <>
          <strong>{profile.supplierName}</strong>
          <span className="it-secondary">
            {profile.businessLine === "ecommerce"
              ? "电商 · 独立建档"
              : profile.nsInternalId
                ? `${profile.account} · NS ${profile.nsInternalId}`
                : "外贸 · 手工建档"}
          </span>
        </>
      ),
    },
    {
      key: "notify",
      header: "是否通知开票",
      render: ({ profile }) => (
        <Badge tone={profile.notify.enabled ? "success" : "neutral"}>
          {profile.notify.enabled ? "通知开票" : "已关闭通知"}
        </Badge>
      ),
    },
    {
      key: "group",
      header: "企微开票群",
      render: ({ profile }) => (
        <>
          {profile.binding?.groupName || "尚未绑定开票群"}
          <span className="it-secondary">
            {profile.binding
              ? `${profile.binding.enabled ? "启用" : "停用"} · 群主：${profile.binding.employee}`
              : "请先绑定开票群"}
          </span>
        </>
      ),
    },
    {
      key: "owner",
      header: "负责人",
      render: ({ profile, owner }) => {
        const titleOwners = profile.owners?.flatMap(({ purchaseTitle, current }) =>
          purchaseTitle && current ? [{ title: purchaseTitle, name: current.memberName }] : [],
        );
        if (!titleOwners?.length) return owner?.current?.memberName || "—";
        return (
          <>
            {titleOwners.map(({ title, name }) => (
              <div key={title}>
                {title}：{name}
              </div>
            ))}
            {owner?.current && <div>其他抬头：{owner.current.memberName}</div>}
          </>
        );
      },
    },
    {
      key: "time",
      header: "群配置更新时间",
      render: ({ profile }) => (profile.binding ? formatTime(profile.binding.updatedAt) : "—"),
    },
    {
      key: "actions",
      header: "操作",
      render: ({ profile }) => (
        <div className="sg-row">
          <Button size="sm" disabled={disabled} onClick={() => onEdit(profile)}>
            {selectedId === profile.supplierId ? "当前维护" : "维护配置"}
          </Button>
          {onEditMaster && (
            <Button size="sm" disabled={disabled} onClick={() => onEditMaster(profile)}>
              修改名称
            </Button>
          )}
        </div>
      ),
    },
  ];
  return (
    <DataTable
      label="供应商统一维护清单"
      rows={rows}
      columns={columns}
      rowKey={(row) => row.key}
      minWidth={1180}
      rowTone={(row) => (row.profile.supplierId === selectedId ? "accent" : undefined)}
    />
  );
}
